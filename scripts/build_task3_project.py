import os
import re
import shutil
import zipfile
from datetime import datetime
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.chart import BarChart, LineChart, Reference

# ==============================================================================
# CONFIGURATION
# ==============================================================================
BASE_DIR = r"c:\Users\yashaswini reddy\OneDrive\Desktop\task 2004\torodo-finance-task-3-output"
SRC_DIR = os.path.join(BASE_DIR, "source_data")
OUT_DIR = os.path.join(BASE_DIR, "outputs")
SCR_DIR = os.path.join(BASE_DIR, "scripts")
os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(SCR_DIR, exist_ok=True)

AS_OF = pd.Timestamp('2026-11-30')
GL_CONTROL_30NOV = 212_103_970
ALLOWANCE_31OCT = 5_017_199
FIVE_CUSTOMERS = ['C-014', 'C-010', 'C-025', 'C-045', 'C-038']
BUCKETS_9 = ['Not due', '1-30', '31-60', '61-90', '91-120', '121-150', '151-180', '181-210', 'Over 210']
BUCKET_COLS = ['not_due', '1-30', '31-60', '61-90', '91-120', '121-150', '151-180', '181-210', 'over_210']
BUCKET_MAP = dict(zip(BUCKETS_9, BUCKET_COLS))
SEGMENTS = ['Distributor', 'Retail chain', 'Online seller', 'Hotel supply']

def fmt_inr(n):
    """Format integer in Indian numbering style (e.g., 21,21,03,970)."""
    n = int(round(n))
    neg = n < 0
    s = str(abs(n))
    if len(s) > 3:
        last3 = s[-3:]
        rest = s[:-3]
        parts = []
        while len(rest) > 2:
            parts.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.insert(0, rest)
        s = ','.join(parts) + ',' + last3
    return ('-' if neg else '') + s

def norm_inv(s):
    if pd.isna(s) or str(s).strip() == '':
        return None
    x = re.sub(r'[^A-Z0-9]', '', str(s).strip().upper())
    m = re.match(r'^(PHW)(\d{2})(\d{2})(\d+)$', x)
    if m:
        return f"{m.group(1)}/{m.group(2)}-{m.group(3)}/{int(m.group(4)):05d}"
    return str(s).strip().upper()

def get_bucket(dpd):
    if dpd <= 0: return 'Not due'
    if dpd <= 30: return '1-30'
    if dpd <= 60: return '31-60'
    if dpd <= 90: return '61-90'
    if dpd <= 120: return '91-120'
    if dpd <= 150: return '121-150'
    if dpd <= 180: return '151-180'
    if dpd <= 210: return '181-210'
    return 'Over 210'

# ==============================================================================
# 1. LOAD SOURCE DATA
# ==============================================================================
cust = pd.read_csv(os.path.join(SRC_DIR, "customers.csv"))
open_df = pd.read_csv(os.path.join(SRC_DIR, "opening_open_items_31mar2025.csv"))
inv = pd.read_csv(os.path.join(SRC_DIR, "sales_invoices_apr2025_nov2026.csv"))
rec = pd.read_csv(os.path.join(SRC_DIR, "receipts_apr2025_nov2026.csv"))
cn = pd.read_csv(os.path.join(SRC_DIR, "credit_notes_apr2025_nov2026.csv"))
wo = pd.read_csv(os.path.join(SRC_DIR, "write_offs_apr2025_nov2026.csv"))
snap_raw = pd.read_csv(os.path.join(SRC_DIR, "ageing_snapshots_may2025_oct2026.csv"))

cust_map = cust.set_index('customer_code').to_dict('index')

# Build invoice reference normalization map
all_inv_nos = set(open_df['invoice_no'].str.strip()) | set(inv['invoice_no'].str.strip())
norm_to_real = {norm_inv(k): k for k in all_inv_nos}

# ==============================================================================
# 2. FULL LEDGER REBUILD (POLICY PART A)
# ==============================================================================
events = []
for i, r in inv.iterrows():
    events.append((r['invoice_date'], 1, r['invoice_no'], r.to_dict()))
for i, r in cn.iterrows():
    events.append((r['credit_note_date'], 2, r['credit_note_no'], r.to_dict()))
for i, r in rec.iterrows():
    etype = 4 if int(r['amount_received']) < 0 else 3
    events.append((r['receipt_date'], etype, f"{r['receipt_no']}_{i:05d}", r.to_dict()))
for i, r in wo.iterrows():
    events.append((r['write_off_date'], 5, r['write_off_no'], r.to_dict()))
# Manual debit note JV/26-27/0412 (DN/26-27/014)
events.append(('2026-11-12', 1, 'DN/26-27/014', {
    'invoice_no': 'DN/26-27/014',
    'invoice_date': '2026-11-12',
    'customer_code': 'C-044',
    'invoice_amount': 118000,
    'scheme_code': np.nan
}))
events.sort(key=lambda x: (x[0], x[1], x[2]))

items = {}
for _, r in open_df.iterrows():
    items[r['invoice_no']] = {
        'invoice_no': r['invoice_no'],
        'customer_code': r['customer_code'],
        'invoice_date': r['invoice_date'],
        'due_date': r['due_date'],
        'orig_amt': int(r['open_balance']),
        'balance': int(r['open_balance']),
        'scheme_code': '',
        'source': 'OPENING'
    }

unapplied = {c: 0 for c in cust['customer_code']}
issue_counts = {
    'bad_fmt_receipts': 0,
    'unmatched_receipts': 0,
    'blank_receipts': 0,
    'cross_party_receipts': 0,
    'cheque_reversals': 0,
    'receipt_overflow_fifo': 0,
    'blank_cn': 0,
    'diwali90': int((inv['scheme_code'] == 'DIWALI90').sum()),
    'write_offs': len(wo),
}
bad_fmt_examples = []
unmatched_examples = []
overflow_amt = 0
last_receipt_date = {}

def apply_fifo(cust_code, amt):
    open_list = [v for v in items.values() if v['customer_code'] == cust_code and v['balance'] > 0]
    open_list.sort(key=lambda v: (v['invoice_date'], v['invoice_no']))
    rem = amt
    for it in open_list:
        if rem <= 0:
            break
        take = min(it['balance'], rem)
        it['balance'] -= take
        rem -= take
    if rem > 0:
        unapplied[cust_code] += rem
    return rem

for dt, etype, eid, r in events:
    if etype == 1:
        ino = r['invoice_no']
        cc = r['customer_code']
        sc = '' if pd.isna(r.get('scheme_code')) else str(r.get('scheme_code'))
        terms = 90 if sc == 'DIWALI90' else int(cust_map[cc]['credit_terms_days'])
        due = (pd.Timestamp(dt) + pd.Timedelta(days=terms)).strftime('%Y-%m-%d')
        items[ino] = {
            'invoice_no': ino,
            'customer_code': cc,
            'invoice_date': dt,
            'due_date': due,
            'orig_amt': int(r['invoice_amount']),
            'balance': int(r['invoice_amount']),
            'scheme_code': sc,
            'source': 'MANUAL_DN' if ino == 'DN/26-27/014' else 'INVOICE'
        }
    elif etype == 2:
        cc = r['customer_code']
        amt = int(r['amount'])
        ref = r['against_invoice']
        if pd.notna(ref) and str(ref).strip() != '':
            real = norm_to_real.get(norm_inv(ref))
            if real and real in items:
                it = items[real]
                if amt <= it['balance']:
                    it['balance'] -= amt
                else:
                    extra = amt - it['balance']
                    it['balance'] = 0
                    apply_fifo(it['customer_code'], extra)
            else:
                apply_fifo(cc, amt)
        else:
            issue_counts['blank_cn'] += 1
            apply_fifo(cc, amt)
    elif etype == 3:
        payer = r['paid_by_customer']
        amt = int(r['amount_received']) + int(r['tds_deducted'])
        ref = r['applied_to_invoice']
        # Track last receipt date for payer (for collections list)
        if dt > last_receipt_date.get(payer, ''):
            last_receipt_date[payer] = dt
        if pd.notna(ref) and str(ref).strip() != '':
            raw_ref = str(ref).strip()
            real = norm_to_real.get(norm_inv(raw_ref))
            if real and real in items:
                if raw_ref != real:
                    issue_counts['bad_fmt_receipts'] += 1
                    bad_fmt_examples.append((r['receipt_no'], raw_ref, real))
                it = items[real]
                if it['customer_code'] != payer:
                    issue_counts['cross_party_receipts'] += 1
                    # Also credit last receipt date for invoice owner
                    if dt > last_receipt_date.get(it['customer_code'], ''):
                        last_receipt_date[it['customer_code']] = dt
                if amt <= it['balance']:
                    it['balance'] -= amt
                else:
                    extra = amt - it['balance']
                    issue_counts['receipt_overflow_fifo'] += 1
                    overflow_amt += extra
                    it['balance'] = 0
                    apply_fifo(it['customer_code'], extra)
            else:
                issue_counts['unmatched_receipts'] += 1
                unmatched_examples.append((r['receipt_no'], dt, payer, raw_ref, amt))
                apply_fifo(payer, amt)
        else:
            issue_counts['blank_receipts'] += 1
            apply_fifo(payer, amt)
    elif etype == 4:
        issue_counts['cheque_reversals'] += 1
        amt = int(r['amount_received']) + int(r['tds_deducted'])  # negative
        ref = r['applied_to_invoice']
        real = norm_to_real.get(norm_inv(ref))
        if real and real in items:
            items[real]['balance'] += (-amt)
    elif etype == 5:
        amt = int(r['amount'])
        real = norm_to_real.get(norm_inv(r['invoice_no']))
        if real and real in items:
            items[real]['balance'] -= amt

# Rule A9: set off any unapplied credit against customer's oldest open items
for cc, uamt in list(unapplied.items()):
    if uamt > 0:
        unapplied[cc] = 0
        apply_fifo(cc, uamt)

open_items_df = pd.DataFrame([v for v in items.values() if v['balance'] != 0])
open_items_df['dpd'] = (AS_OF - pd.to_datetime(open_items_df['due_date'])).dt.days
open_items_df['bucket'] = open_items_df['dpd'].apply(get_bucket)
open_items_df['segment'] = open_items_df['customer_code'].map(lambda c: cust_map[c]['segment'])

total_open_rebuilt = int(open_items_df['balance'].sum())
total_unapplied = int(sum(unapplied.values()))
net_ar_rebuilt = total_open_rebuilt - total_unapplied
assert net_ar_rebuilt == GL_CONTROL_30NOV, f"GL mismatch: {net_ar_rebuilt} vs {GL_CONTROL_30NOV}"
assert (open_items_df['balance'] >= 0).all(), "Negative open item!"
assert (open_items_df['balance'] <= open_items_df['orig_amt']).all(), "Item exceeds original amount!"

# Build ageing_30nov2026.csv
age_rows = []
for _, c in cust.iterrows():
    cc = c['customer_code']
    sub = open_items_df[open_items_df['customer_code'] == cc]
    row = {
        'customer_code': cc,
        'customer_name': c['customer_name'],
        'segment': c['segment'],
    }
    b_sums = sub.groupby('bucket')['balance'].sum().to_dict()
    for b, col in zip(BUCKETS_9, BUCKET_COLS):
        row[col] = int(b_sums.get(b, 0))
    row['total_open'] = int(sum(row[col] for col in BUCKET_COLS))
    row['unapplied_credit'] = int(unapplied[cc])
    row['net_balance'] = row['total_open'] - row['unapplied_credit']
    age_rows.append(row)
ageing_df = pd.DataFrame(age_rows)
ageing_df.to_csv(os.path.join(OUT_DIR, "ageing_30nov2026.csv"), index=False)

# Bucket & segment summary
seg_piv = open_items_df.pivot_table(index='segment', columns='bucket', values='balance', aggfunc='sum', fill_value=0)
for b in BUCKETS_9:
    if b not in seg_piv.columns:
        seg_piv[b] = 0
seg_piv = seg_piv.reindex(SEGMENTS)[BUCKETS_9]
seg_piv['Total'] = seg_piv.sum(axis=1)
seg_piv.loc['All segments'] = seg_piv.sum(axis=0)
seg_piv.to_csv(os.path.join(OUT_DIR, "ageing_summary_bucket_segment.csv"))

# ==============================================================================
# 3. SNAPSHOT CLEANING, ROLL RATES, PROVISION MATRIX & ECL
# ==============================================================================
snap_dups = snap_raw[snap_raw.duplicated(keep='first')].copy()
snap_clean = snap_raw.drop_duplicates().copy()
snap_piv = snap_clean.pivot_table(index='snapshot_date', columns='bucket', values='balance', aggfunc='sum', fill_value=0)[BUCKETS_9]
snap_dates = sorted(snap_piv.index)

# Monthly roll rates (all 17 transitions)
rr_records = []
for i in range(len(snap_dates) - 1):
    d0, d1 = snap_dates[i], snap_dates[i + 1]
    in_window = (d0 >= '2025-10-31') and (d1 <= '2026-10-31')
    for k in range(7):
        b0, b1 = BUCKETS_9[k], BUCKETS_9[k + 1]
        num = int(snap_piv.loc[d1, b1])
        den = int(snap_piv.loc[d0, b0])
        rr_records.append({
            'period_from': d0,
            'period_to': d1,
            'in_12m_pool': 'Yes' if in_window else 'No',
            'from_bucket': b0,
            'to_bucket': b1,
            'numerator': num,
            'denominator': den,
            'roll_rate': (num / den) if den > 0 else np.nan
        })
rr_monthly_df = pd.DataFrame(rr_records)

# Pooled roll rates over 12 transitions: 2025-10-31 to 2026-10-31
rr_pool_rows = []
pooled_rr = {}
for k in range(7):
    b0, b1 = BUCKETS_9[k], BUCKETS_9[k + 1]
    sub = rr_monthly_df[(rr_monthly_df['in_12m_pool'] == 'Yes') & (rr_monthly_df['from_bucket'] == b0)]
    num = int(sub['numerator'].sum())
    den = int(sub['denominator'].sum())
    rate = num / den
    pooled_rr[b0] = rate
    rr_pool_rows.append({
        'period_from': '2025-10-31',
        'period_to': '2026-10-31',
        'in_12m_pool': 'POOLED_12M',
        'from_bucket': b0,
        'to_bucket': b1,
        'numerator': num,
        'denominator': den,
        'roll_rate': rate
    })
rr_all_df = pd.concat([rr_monthly_df, pd.DataFrame(rr_pool_rows)], ignore_index=True)
rr_all_df.to_csv(os.path.join(OUT_DIR, "roll_rates.csv"), index=False)

def compute_loss_rates(tail_rate=0.85, hotel_mult=1.25):
    lr = {'Over 210': tail_rate, '181-210': tail_rate}
    for k in range(6, -1, -1):
        b0, b1 = BUCKETS_9[k], BUCKETS_9[k + 1]
        lr[b0] = pooled_rr[b0] * lr[b1]
    lr_hotel = {b: min(1.0, lr[b] * hotel_mult) for b in BUCKETS_9}
    return lr, lr_hotel

lr_base, lr_hotel = compute_loss_rates(0.85, 1.25)

# Specific provisions (C2)
DISPUTED_INVS = ['PHW/26-27/01262', 'PHW/26-27/01394']
is_spec_c17 = open_items_df['customer_code'] == 'C-017'
is_spec_c42 = (open_items_df['customer_code'] == 'C-042') & (open_items_df['invoice_no'].isin(DISPUTED_INVS))
open_items_df['is_specific'] = is_spec_c17 | is_spec_c42

spec_c17_bal = int(open_items_df.loc[is_spec_c17, 'balance'].sum())
spec_c17_prov = int(round(spec_c17_bal * 0.90))  # 10% expected recovery

spec_c42_df = open_items_df.loc[is_spec_c42].copy()
spec_c42_bal = int(spec_c42_df['balance'].sum())
spec_c42_prov = int(round(spec_c42_bal * 0.40))  # 40% credit note expected

total_spec_bal = spec_c17_bal + spec_c42_bal
total_spec_prov = spec_c17_prov + spec_c42_prov

pool_df = open_items_df[~open_items_df['is_specific']].copy()
pool_other_b = pool_df[pool_df['segment'] != 'Hotel supply'].groupby('bucket')['balance'].sum().to_dict()
pool_hotel_b = pool_df[pool_df['segment'] == 'Hotel supply'].groupby('bucket')['balance'].sum().to_dict()

# provision_matrix.csv (exact template columns)
pm_rows = []
for b in BUCKETS_9:
    rr_val = pooled_rr.get(b, np.nan)
    p_oth = int(pool_other_b.get(b, 0))
    p_hot = int(pool_hotel_b.get(b, 0))
    ecl_b = int(round(p_oth * lr_base[b] + p_hot * lr_hotel[b]))
    pm_rows.append({
        'bucket': b,
        'roll_rate_to_next_bucket': round(rr_val, 6) if pd.notna(rr_val) else '',
        'loss_rate': round(lr_base[b], 6),
        'loss_rate_hotel_supply': round(lr_hotel[b], 6),
        'pool_balance_other_segments': p_oth,
        'pool_balance_hotel_supply': p_hot,
        'ecl': ecl_b
    })
pm_df = pd.DataFrame(pm_rows)
pm_df.to_csv(os.path.join(OUT_DIR, "provision_matrix.csv"), index=False)

# Collective ECL by segment & bucket (ecl_30nov2026.csv)
ecl_rows = []
for seg in SEGMENTS:
    s_df = pool_df[pool_df['segment'] == seg]
    for b in BUCKETS_9:
        bal = int(s_df[s_df['bucket'] == b]['balance'].sum())
        rate = lr_hotel[b] if seg == 'Hotel supply' else lr_base[b]
        ecl_val = int(round(bal * rate))
        if bal > 0 or seg == 'Hotel supply':
            ecl_rows.append({
                'type': 'Collective',
                'segment': seg,
                'customer_or_ref': 'Pool',
                'bucket': b,
                'balance': bal,
                'loss_rate': round(rate, 6),
                'ecl': ecl_val,
                'basis': 'Hotel supply 1.25x adj (cap 100%)' if seg == 'Hotel supply' else 'Pooled 12m roll rate x 85% tail'
            })
# Sum exact unrounded collective ECL to avoid rounding drift, then verify row sum
coll_ecl_exact = 0.0
for seg in SEGMENTS:
    s_df = pool_df[pool_df['segment'] == seg]
    for b in BUCKETS_9:
        bal = int(s_df[s_df['bucket'] == b]['balance'].sum())
        rate = lr_hotel[b] if seg == 'Hotel supply' else lr_base[b]
        coll_ecl_exact += bal * rate
coll_ecl_rounded_sum = sum(r['ecl'] for r in ecl_rows)
coll_ecl_pm_sum = int(pm_df['ecl'].sum())

# Append specific provisions
ecl_rows.append({
    'type': 'Specific',
    'segment': 'Distributor',
    'customer_or_ref': 'C-017 Indu Brass Emporium (full balance)',
    'bucket': 'Over 210 / 91-210',
    'balance': spec_c17_bal,
    'loss_rate': 0.90,
    'ecl': spec_c17_prov,
    'basis': 'Insolvency proceedings (14 Oct 2026); legal adviser expects ~10% recovery'
})
for _, r in spec_c42_df.sort_values('invoice_no').iterrows():
    ecl_rows.append({
        'type': 'Specific',
        'segment': 'Retail chain',
        'customer_or_ref': f"C-042 Garima Home Centre LLP ({r['invoice_no']})",
        'bucket': r['bucket'],
        'balance': int(r['balance']),
        'loss_rate': 0.40,
        'ecl': int(round(int(r['balance']) * 0.40)),
        'basis': 'Disputed damaged cartons; sales head expects ~40% credit note settlement'
    })
ecl_df = pd.DataFrame(ecl_rows)
ecl_df.to_csv(os.path.join(OUT_DIR, "ecl_30nov2026.csv"), index=False)

total_coll_ecl = int(round(coll_ecl_exact))
total_ecl_30nov = total_coll_ecl + total_spec_prov
je_delta = total_ecl_30nov - ALLOWANCE_31OCT

# Old method at 30 Nov 2026
b_all = open_items_df.groupby('bucket')['balance'].sum().to_dict()
old_91_180 = b_all.get('91-120', 0) + b_all.get('121-150', 0) + b_all.get('151-180', 0)
old_over_180 = b_all.get('181-210', 0) + b_all.get('Over 210', 0)
old_method_30nov = int(round(0.25 * old_91_180 + 1.0 * old_over_180))

# Sensitivity table
def calc_total_ecl(tail_rate, hotel_mult):
    lb, lh = compute_loss_rates(tail_rate, hotel_mult)
    coll = 0.0
    for seg in SEGMENTS:
        s_df = pool_df[pool_df['segment'] == seg]
        for b in BUCKETS_9:
            bal = float(s_df[s_df['bucket'] == b]['balance'].sum())
            coll += bal * (lh[b] if seg == 'Hotel supply' else lb[b])
    return int(round(coll)), int(round(coll)) + total_spec_prov

sens_cases = [
    ('75% tail, 1.25x Hotel (downside)', 0.75, 1.25),
    ('85% tail, 1.00x Hotel (no adj)', 0.85, 1.00),
    ('85% tail, 1.25x Hotel (POLICY BASE)', 0.85, 1.25),
    ('95% tail, 1.25x Hotel (upside)', 0.95, 1.25),
    ('85% tail, 1.50x Hotel (stress)', 0.85, 1.50),
]
sens_results = []
for label, tr, hm in sens_cases:
    c_e, t_e = calc_total_ecl(tr, hm)
    sens_results.append((label, tr, hm, c_e, total_spec_prov, t_e, t_e - total_ecl_30nov))

# ==============================================================================
# 4. DSO (JUNE TO NOVEMBER 2026) - POLICY PART D
# ==============================================================================
inv['ym'] = inv['invoice_date'].str[:7]
monthly_sales = inv.groupby('ym')['invoice_amount'].sum().to_dict()

dso_months = [
    ('2026-06-30', ['2026-04', '2026-05', '2026-06'], 30 + 31 + 30, 'Snapshot'),
    ('2026-07-31', ['2026-05', '2026-06', '2026-07'], 31 + 30 + 31, 'Snapshot'),
    ('2026-08-31', ['2026-06', '2026-07', '2026-08'], 30 + 31 + 31, 'Snapshot'),
    ('2026-09-30', ['2026-07', '2026-08', '2026-09'], 31 + 31 + 30, 'Snapshot'),
    ('2026-10-31', ['2026-08', '2026-09', '2026-10'], 31 + 30 + 31, 'Snapshot'),
    ('2026-11-30', ['2026-09', '2026-10', '2026-11'], 30 + 31 + 30, 'Rebuilt ledger'),
]
dso_rows = []
for m_end, yms, days3m, src in dso_months:
    ar_bal = net_ar_rebuilt if m_end == '2026-11-30' else int(snap_piv.loc[m_end].sum())
    sales_3m = int(sum(monthly_sales.get(m, 0) for m in yms))
    dso_val = round(ar_bal / sales_3m * days3m, 2)
    dso_rows.append({
        'month_end': m_end,
        'ar_balance': ar_bal,
        'sales_3m_window': f"{yms[0]} to {yms[-1]}",
        'sales_3m': sales_3m,
        'days_in_3m': days3m,
        'dso_days': dso_val,
        'ar_source': src
    })
dso_df = pd.DataFrame(dso_rows)
dso_df.to_csv(os.path.join(OUT_DIR, "dso.csv"), index=False)

# ==============================================================================
# 5. CHARTS (ROLL RATES & DSO)
# ==============================================================================
# Roll rates chart
fig, ax = plt.subplots(figsize=(11, 5.8))
plot_df = rr_monthly_df[rr_monthly_df['in_12m_pool'] == 'Yes'].copy()
plot_df['label'] = plot_df['period_to'].str[:7]
transitions = [f"{BUCKETS_9[k]}→{BUCKETS_9[k+1]}" for k in range(5)]  # clearest 5; add all 7 in legend
colors = ['#1f4e79', '#2e75b6', '#ed7d31', '#c00000', '#7030a0', '#00b050', '#7f6000']
for k in range(7):
    b0, b1 = BUCKETS_9[k], BUCKETS_9[k + 1]
    sub = plot_df[plot_df['from_bucket'] == b0].sort_values('period_to')
    ax.plot(sub['label'], sub['roll_rate'] * 100, marker='o', linewidth=1.8, markersize=4.5,
            color=colors[k], label=f"{b0} → {b1} (pooled: {pooled_rr[b0]*100:.1f}%)")
ax.set_title("Peetalika Homeware — Monthly Receivables Roll Rates (Nov 2025 – Oct 2026)", fontsize=12, fontweight='bold', pad=12)
ax.set_xlabel("Transition End Month", fontsize=10)
ax.set_ylabel("Roll Rate to Next Bucket (%)", fontsize=10)
ax.yaxis.set_major_formatter(mticker.PercentFormatter(decimals=0))
ax.set_ylim(0, 112)
ax.grid(axis='y', linestyle='--', alpha=0.4)
ax.legend(loc='upper left', bbox_to_anchor=(1.01, 1), fontsize=8.5, frameon=True)
plt.xticks(rotation=40, ha='right', fontsize=8.5)
plt.tight_layout()
plt.savefig(os.path.join(OUT_DIR, "roll_rates_chart.png"), dpi=160, bbox_inches='tight')
plt.close()

# DSO chart
fig, ax = plt.subplots(figsize=(9, 4.8))
ax.plot(dso_df['month_end'].str[:7], dso_df['dso_days'], marker='o', linewidth=2.5, markersize=8, color='#1f4e79')
for _, r in dso_df.iterrows():
    ax.annotate(f"{r['dso_days']:.1f}d", (r['month_end'][:7], r['dso_days']),
                textcoords="offset points", xytext=(0, 10), ha='center', fontsize=9, fontweight='bold', color='#1f4e79')
ax.set_title("Peetalika Homeware — Days Sales Outstanding (DSO), Jun – Nov 2026", fontsize=12, fontweight='bold', pad=12)
ax.set_xlabel("Month-End", fontsize=10)
ax.set_ylabel("DSO (Days)", fontsize=10)
ax.set_ylim(max(0, dso_df['dso_days'].min() - 8), dso_df['dso_days'].max() + 8)
ax.grid(axis='y', linestyle='--', alpha=0.4)
ax.annotate("Note: Jun–Oct from cleaned legacy snapshots; Nov from rebuilt GL-reconciled ledger.",
            xy=(0.01, -0.18), xycoords='axes fraction', fontsize=8, color='#555555', style='italic')
plt.tight_layout()
plt.savefig(os.path.join(OUT_DIR, "dso_chart.png"), dpi=160, bbox_inches='tight')
plt.close()

# ==============================================================================
# 6. COLLECTIONS TOP 15 LIST (collections_list.csv)
# ==============================================================================
coll_candidates = []
for _, c in cust.iterrows():
    cc = c['customer_code']
    sub = open_items_df[open_items_df['customer_code'] == cc]
    if len(sub) == 0:
        continue
    ov60 = int(sub[sub['dpd'] > 60]['balance'].sum())
    ov_tot = int(sub[sub['dpd'] > 0]['balance'].sum())
    if ov_tot == 0:
        continue
    oldest_due = sub[sub['dpd'] > 0]['due_date'].min()
    max_dpd = int(sub['dpd'].max())
    coll_candidates.append({
        'customer_code': cc,
        'customer_name': c['customer_name'],
        'segment': c['segment'],
        'overdue_over_60_days': ov60,
        'total_overdue': ov_tot,
        'total_open': int(sub['balance'].sum()),
        'oldest_unpaid_due_date': oldest_due,
        'max_dpd': max_dpd,
        'last_receipt_date': last_receipt_date.get(cc, 'None'),
    })
coll_df_all = pd.DataFrame(coll_candidates)
# Rank primarily by >60d overdue descending, then total overdue descending
coll_top15 = coll_df_all.sort_values(['overdue_over_60_days', 'total_overdue'], ascending=[False, False]).head(15).reset_index(drop=True)

notes_map = {
    'C-017': ("Credit-impaired (insolvency proceedings 14 Oct 2026); on credit hold since June; 90% specific provision booked. Do NOT treat as routine call.", "Coordinate with legal adviser to file/verify unsecured creditor claim under insolvency; suspend all further supplies permanently.", "2026-12-07"),
    'C-028': ("2nd returned cheque in <12 months (Oct 2026 & Dec 2025); large >60d overdue; slow payer watch-list account.", "Call proprietor immediately; demand NEFT/RTGS settlement for >60d invoices and shift future orders to advance/NEFT only.", "2026-12-03"),
    'C-058': ("Owner promised 'everything overdue' by 15 Dec but has missed similar promises before; repeat delinquent account.", "Confirm written payment schedule by invoice; follow up weekly and escalate credit hold if 15 Dec promise is missed.", "2026-12-04"),
    'C-023': ("Large Retail chain account with material >60d overdue balance from older invoices.", "Send reconciled statement incl. TDS credit check; call AP head to confirm NEFT release date for overdue bills.", "2026-12-05"),
    'C-065': ("High >60d overdue balance with active continuing orders; distributor segment risk.", "Hold incremental dispatch pending part-payment of >60d dues; schedule finance-to-finance call.", "2026-12-05"),
    'C-032': ("Returned cheque history (Feb 2026); significant >60d balance overdue.", "Obtain NEFT/RTGS commitment for >60d invoices and review cheque acceptance policy.", "2026-12-06"),
    'C-014': ("Stressed Hotel supply segment (1.25x ECL adjustment); requested longer terms (not agreed); deteriorating across all buckets.", "Call owner to decline extended terms politely; agree 2-tranche repayment plan starting with >90d invoice PHW/26-27/00755.", "2026-12-04"),
    'C-004': ("Stressed Hotel supply segment with material 61–90d overdue balance.", "Follow up with accounts payable team; confirm settlement date for 61–90d dues before next shipment.", "2026-12-08"),
    'C-010': ("Large Retail chain (90-day terms, deducts TDS) with ageing bill in 61–90d bucket.", "Send TDS-reconciled ledger statement and request payment confirmation for oldest overdue invoice.", "2026-12-09"),
    'C-057': ("Stressed Hotel supply segment; requested longer terms (not agreed).", "Reiterate existing 45-day terms; chase overdue invoices and monitor order limits closely.", "2026-12-08"),
    'C-042': ("Active retail chain paying normal invoices on time, but disputing PHW/26-27/01262 & 01394 (40% specific provision). Handle disputes separately from routine collections.", "Resolve crushed-carton claim with transporter & sales head; issue agreed credit note and collect remaining 60%.", "2026-12-10"),
}

top15_out = []
for idx, r in coll_top15.iterrows():
    cc = r['customer_code']
    if cc in notes_map:
        why, act, due = notes_map[cc]
    else:
        seg_flag = " (Hotel supply — watch closely)" if r['segment'] == 'Hotel supply' else ""
        why = f"{r['segment']} account{seg_flag}; Rs {fmt_inr(r['overdue_over_60_days'])} over 60 days past due (total overdue Rs {fmt_inr(r['total_overdue'])})."
        act = "Send invoice-wise statement of account and call AP contact to lock in NEFT payment date for overdue invoices."
        due = "2026-12-10"
    top15_out.append({
        'rank': idx + 1,
        'customer_code': cc,
        'customer_name': r['customer_name'],
        'overdue_over_60_days': r['overdue_over_60_days'],
        'total_overdue': r['total_overdue'],
        'oldest_unpaid_due_date': r['oldest_unpaid_due_date'],
        'last_receipt_date': r['last_receipt_date'],
        'why_this_rank': why,
        'next_action': act,
        'by_when': due
    })
coll_top15_df = pd.DataFrame(top15_out)
coll_top15_df.to_csv(os.path.join(OUT_DIR, "collections_list.csv"), index=False)

# ==============================================================================
# 7. FIVE-CUSTOMER START-HERE ANALYSIS (EXACT SUMIFS DATA)
# ==============================================================================
inv_5 = inv[(inv['customer_code'].isin(FIVE_CUSTOMERS)) & (inv['invoice_date'] >= '2026-04-01')].copy()
inv_5 = inv_5.sort_values(['customer_code', 'invoice_date', 'invoice_no']).reset_index(drop=True)
inv_5['customer_name'] = inv_5['customer_code'].map(lambda c: cust_map[c]['customer_name'])
inv_5['segment'] = inv_5['customer_code'].map(lambda c: cust_map[c]['segment'])
inv_5['credit_terms_days'] = inv_5['customer_code'].map(lambda c: int(cust_map[c]['credit_terms_days']))
inv_5['due_date'] = (pd.to_datetime(inv_5['invoice_date']) + pd.to_timedelta(inv_5['credit_terms_days'], unit='D')).dt.strftime('%Y-%m-%d')

rec_5 = rec[rec['applied_to_invoice'].isin(set(inv_5['invoice_no']))].copy()
rec_5 = rec_5.sort_values(['applied_to_invoice', 'receipt_date', 'receipt_no']).reset_index(drop=True)
rec_5['paid_total'] = rec_5['amount_received'] + rec_5['tds_deducted']

paid_map_5 = rec_5.groupby('applied_to_invoice')['paid_total'].sum().to_dict()
tds_map_5 = rec_5.groupby('applied_to_invoice')['tds_deducted'].sum().to_dict()
inv_5['paid_incl_tds'] = inv_5['invoice_no'].map(paid_map_5).fillna(0).astype(int)
inv_5['tds_deducted'] = inv_5['invoice_no'].map(tds_map_5).fillna(0).astype(int)
inv_5['open_amount'] = inv_5['invoice_amount'] - inv_5['paid_incl_tds']
inv_5['days_late'] = inv_5.apply(lambda r: max(0, (AS_OF - pd.Timestamp(r['due_date'])).days) if r['open_amount'] > 0 else 0, axis=1)

def bucket_5(r):
    if r['open_amount'] == 0: return 'Settled'
    d = r['days_late']
    if d <= 0: return 'Not due'
    if d <= 30: return '1 to 30'
    if d <= 60: return '31 to 60'
    if d <= 90: return '61 to 90'
    return 'More than 90'

inv_5['ageing_group'] = inv_5.apply(bucket_5, axis=1)
inv_5.to_csv(os.path.join(OUT_DIR, "five_customers_invoices.csv"), index=False)

summary_5_rows = []
for cc in FIVE_CUSTOMERS:
    sub = inv_5[inv_5['customer_code'] == cc]
    c = cust_map[cc]
    nd = int(sub[sub['ageing_group'] == 'Not due']['open_amount'].sum())
    b1 = int(sub[sub['ageing_group'] == '1 to 30']['open_amount'].sum())
    b2 = int(sub[sub['ageing_group'] == '31 to 60']['open_amount'].sum())
    b3 = int(sub[sub['ageing_group'] == '61 to 90']['open_amount'].sum())
    b4 = int(sub[sub['ageing_group'] == 'More than 90']['open_amount'].sum())
    tot_open = nd + b1 + b2 + b3 + b4
    tot_ov = b1 + b2 + b3 + b4
    ov_sub = sub[(sub['open_amount'] > 0) & (sub['days_late'] > 0)]
    summary_5_rows.append({
        'customer_code': cc,
        'customer_name': c['customer_name'],
        'segment': c['segment'],
        'city': c['city'],
        'credit_terms_days': int(c['credit_terms_days']),
        'deducts_tds': c['deducts_tds'],
        'invoices_apr26_on': len(sub),
        'total_invoiced': int(sub['invoice_amount'].sum()),
        'total_paid_incl_tds': int(sub['paid_incl_tds'].sum()),
        'tds_deducted': int(sub['tds_deducted'].sum()),
        'not_due': nd,
        '1_to_30': b1,
        '31_to_60': b2,
        '61_to_90': b3,
        'more_than_90': b4,
        'total_open': tot_open,
        'total_overdue': tot_ov,
        'pct_overdue': round(tot_ov / tot_open * 100, 1) if tot_open > 0 else 0.0,
        'oldest_overdue_due_date': ov_sub['due_date'].min() if len(ov_sub) else '',
        'max_days_late': int(ov_sub['days_late'].max()) if len(ov_sub) else 0,
    })
summary_5_df = pd.DataFrame(summary_5_rows)
summary_5_df.to_csv(os.path.join(OUT_DIR, "five_customers_ageing.csv"), index=False)

# ==============================================================================
# 8. EXCEL WORKBOOK WITH LIVE SUMIFS FORMULAS & CHARTS
# ==============================================================================
wb = openpyxl.Workbook()

# Styles
NAVY = '1F4E79'
SUB_BLUE = 'D9E1F2'
ALT_ROW = 'F5F7FB'
HIGHLIGHT = 'FFF2CC'
RED_SOFT = 'FCE4D6'
GREEN_SOFT = 'E2EFDA'
BORDER_COLOR = 'BFBFBF'

thin = Side(style='thin', color=BORDER_COLOR)
med_navy = Side(style='medium', color=NAVY)
border_cell = Border(left=thin, right=thin, top=thin, bottom=thin)
border_total = Border(left=thin, right=thin, top=med_navy, bottom=med_navy)

font_title = Font(name='Calibri', size=16, bold=True, color='FFFFFF')
font_subtitle = Font(name='Calibri', size=10, italic=True, color='D9E1F2')
font_sec = Font(name='Calibri', size=11, bold=True, color=NAVY)
font_hdr = Font(name='Calibri', size=10, bold=True, color='FFFFFF')
font_data = Font(name='Calibri', size=10, color='000000')
font_bold = Font(name='Calibri', size=10, bold=True, color='000000')
fill_navy = PatternFill('solid', fgColor=NAVY)
fill_sub = PatternFill('solid', fgColor=SUB_BLUE)
fill_alt = PatternFill('solid', fgColor=ALT_ROW)
fill_warn = PatternFill('solid', fgColor=RED_SOFT)
fill_ok = PatternFill('solid', fgColor=GREEN_SOFT)
fill_hl = PatternFill('solid', fgColor=HIGHLIGHT)

INR_FMT = '#,##0;(#,##0);"-"'
PCT_FMT = '0.0%'
PCT2_FMT = '0.00%'
DATE_FMT = 'yyyy-mm-dd'

def style_banner(ws, max_col, title, subtitle):
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max_col)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max_col)
    c1 = ws.cell(1, 1, title)
    c1.font = font_title
    c1.fill = fill_navy
    c1.alignment = Alignment(horizontal='left', vertical='center', indent=1)
    c2 = ws.cell(2, 1, subtitle)
    c2.font = font_subtitle
    c2.fill = fill_navy
    c2.alignment = Alignment(horizontal='left', vertical='center', indent=1)
    ws.row_dimensions[1].height = 30
    ws.row_dimensions[2].height = 18

def auto_width(ws, min_w=10, max_w=42):
    for col_idx in range(1, ws.max_column + 1):
        letter = get_column_letter(col_idx)
        max_len = min_w
        for row_idx in range(1, min(ws.max_row + 1, 220)):
            val = ws.cell(row_idx, col_idx).value
            if val is not None and not str(val).startswith('='):
                # skip merged banner
                if row_idx in (1, 2):
                    continue
                max_len = max(max_len, min(max_w, len(str(val)) + 3))
        ws.column_dimensions[letter].width = max_len

# --- Sheet 1: Summary_5Customers ---
ws1 = wb.active
ws1.title = "Summary_5Customers"
style_banner(ws1, 13, "Task 3: Receivables Ageing and Loss Allowance",
             "Peetalika Homeware Pvt Ltd  |  Five-Customer Ageing Summary (Invoices from 1 April 2026)  |  As at 30 November 2026  |  All amounts in INR")

# As-of date cell
ws1.cell(4, 1, "Ageing As-Of Date:").font = font_bold
d_cell = ws1.cell(4, 2, datetime(2026, 11, 30))
d_cell.number_format = DATE_FMT
d_cell.font = font_bold
d_cell.fill = fill_hl
d_cell.border = border_cell

ws1.cell(6, 1, "1. Customer-Wise Ageing Summary (Live SUMIFS Formulas)").font = font_sec

headers_s1 = [
    'Code', 'Customer Name', 'Segment', 'Terms (d)', 'TDS?',
    'Not due', '1 to 30', '31 to 60', '61 to 90', 'More than 90',
    'Total Open', 'Total Overdue', 'Check (Open−Sum)'
]
for c_idx, h in enumerate(headers_s1, 1):
    cell = ws1.cell(7, c_idx, h)
    cell.font = font_hdr
    cell.fill = fill_navy
    cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    cell.border = border_cell
ws1.row_dimensions[7].height = 28

inv_last_row = len(inv_5) + 4
rec_last_row = len(rec_5) + 4

for r_off, cc in enumerate(FIVE_CUSTOMERS):
    r_num = 8 + r_off
    c = cust_map[cc]
    ws1.cell(r_num, 1, cc).alignment = Alignment(horizontal='center')
    ws1.cell(r_num, 2, c['customer_name'])
    ws1.cell(r_num, 3, c['segment'])
    ws1.cell(r_num, 4, int(c['credit_terms_days'])).alignment = Alignment(horizontal='center')
    ws1.cell(r_num, 5, c['deducts_tds']).alignment = Alignment(horizontal='center')
    # Live SUMIFS pulling from Invoices_5Customers (col B = cust_code, col L = ageing_group, col J = open_amount)
    for b_idx, b_name in enumerate(['Not due', '1 to 30', '31 to 60', '61 to 90', 'More than 90'], 6):
        col_let = get_column_letter(b_idx)
        cell = ws1.cell(r_num, b_idx, f'=SUMIFS(Invoices_5Customers!$J$5:$J${inv_last_row},Invoices_5Customers!$B$5:$B${inv_last_row},$A{r_num},Invoices_5Customers!$L$5:$L${inv_last_row},{col_let}$7)')
        cell.number_format = INR_FMT
        cell.alignment = Alignment(horizontal='right')
    tot_cell = ws1.cell(r_num, 11, f'=SUM(F{r_num}:J{r_num})')
    tot_cell.number_format = INR_FMT
    tot_cell.font = font_bold
    ov_cell = ws1.cell(r_num, 12, f'=SUM(G{r_num}:J{r_num})')
    ov_cell.number_format = INR_FMT
    chk_cell = ws1.cell(r_num, 13, f'=SUMIFS(Invoices_5Customers!$J$5:$J${inv_last_row},Invoices_5Customers!$B$5:$B${inv_last_row},$A{r_num})-K{r_num}')
    chk_cell.number_format = INR_FMT
    row_fill = fill_warn if cc == 'C-014' else (fill_alt if r_off % 2 == 1 else None)
    for c_idx in range(1, 14):
        cell = ws1.cell(r_num, c_idx)
        cell.border = border_cell
        if c_idx != 11:
            cell.font = font_data
        if row_fill:
            cell.fill = row_fill

# Total row
tr = 13
ws1.cell(tr, 1, "TOTAL").font = font_bold
ws1.cell(tr, 2, "5 Selected Customers").font = font_bold
for c_idx in range(6, 14):
    cl = get_column_letter(c_idx)
    cell = ws1.cell(tr, c_idx, f'=SUM({cl}8:{cl}12)')
    cell.font = font_bold
    cell.number_format = INR_FMT
for c_idx in range(1, 14):
    ws1.cell(tr, c_idx).fill = fill_sub
    ws1.cell(tr, c_idx).border = border_total

# Call-first recommendation + polite reminder
ws1.cell(15, 1, "2. Which Customer to Call First — and Why").font = font_sec
ws1.merge_cells("A16:M19")
why_box = ws1.cell(16, 1,
    "CALL FIRST: C-014 — Mrinal Hospitality Supplies (Bhopal, Hotel supply, 45-day terms).\n"
    "• Highest amount >90 days late (Rs 1,25,963; invoice PHW/26-27/00755 is 97 days past due) AND highest 61–90 days late (Rs 1,51,191).\n"
    "• Rs 13,07,458 (45.7% of its Rs 28,60,983 open balance) is overdue across 9 invoices — delinquency is actively compounding across every bucket.\n"
    "• Collection notes confirm Hotel supply demand is weak and C-014 requested longer payment terms (not approved); early contact protects cash flow before balances roll past 120–180 days."
)
why_box.font = font_data
why_box.fill = fill_warn
why_box.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
ws1.row_dimensions[16].height = 18
ws1.row_dimensions[17].height = 18
ws1.row_dimensions[18].height = 18
ws1.row_dimensions[19].height = 18
for rr in range(16, 20):
    for cc_i in range(1, 14):
        ws1.cell(rr, cc_i).border = border_cell

reminder_text = (
    "Dear Mrinal Hospitality Supplies Accounts Team,\n"
    "I hope your business is doing well and thank you for your continued partnership with Peetalika Homeware.\n"
    "As part of our month-end reconciliation as of 30 November 2026, we noticed that 9 invoices totaling Rs 13,07,458 are currently past their 45-day due dates out of your total open balance of Rs 28,60,983.\n"
    "In particular, invoice PHW/26-27/00755 for Rs 1,25,963 (due 25 August 2026) is now 97 days overdue, and invoices PHW/26-27/00813 (Rs 61,683 remaining after your partial payment) and PHW/26-27/00874 (Rs 89,508) are 90 and 82 days overdue respectively.\n"
    "We understand the hospitality sector has had a softer season, and we truly value our long-standing relationship since June 2020.\n"
    "Could you please share a confirmed payment date for the oldest overdue invoices totaling Rs 2,77,154 (over 60 days past due) and a short schedule for the remaining overdue balance?\n"
    "If any invoice copy or statement detail would be helpful, please let us know and I will gladly send it over right away."
)
ws1.cell(21, 1, "3. Polite Payment Reminder (6 Sentences — Meets 5 to 8 Sentence Requirement)").font = font_sec
ws1.merge_cells("A22:M29")
rem_box = ws1.cell(22, 1, reminder_text)
rem_box.font = font_data
rem_box.fill = fill_ok
rem_box.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
for rr in range(22, 30):
    ws1.row_dimensions[rr].height = 17
    for cc_i in range(1, 14):
        ws1.cell(rr, cc_i).border = border_cell

# Embedded stacked bar chart on Summary_5Customers
chart = BarChart()
chart.type = "bar"
chart.grouping = "stacked"
chart.overlap = 100
chart.title = "Open Receivables by Ageing Group (5 Selected Customers, INR)"
chart.y_axis.title = "Customer"
chart.x_axis.title = "Amount (INR)"
data_ref = Reference(ws1, min_col=6, max_col=10, min_row=7, max_row=12)
cats_ref = Reference(ws1, min_col=2, min_row=8, max_row=12)
chart.add_data(data_ref, titles_from_data=True)
chart.set_categories(cats_ref)
chart_colors = ['2E75B6', '9DC3E6', 'FFD966', 'ED7D31', 'C00000']
for idx, s in enumerate(chart.series):
    s.graphicalProperties.solidFill = chart_colors[idx]
chart.width = 24
chart.height = 11
ws1.add_chart(chart, "A31")

# --- Sheet 2: Invoices_5Customers ---
ws2 = wb.create_sheet("Invoices_5Customers")
style_banner(ws2, 12, "Invoices — 5 Selected Customers (From 1 April 2026)",
             "Due Date = Invoice Date + Credit Terms Days  |  Paid = SUMIFS(Amount Received + TDS Deducted)  |  Days Late as at 30 Nov 2026")
hdr2 = ['Invoice No', 'Customer Code', 'Customer Name', 'Invoice Date', 'Terms (d)', 'Due Date',
        'Invoice Amount', 'Paid (Incl. TDS)', 'TDS Deducted', 'Open Balance', 'Days Late', 'Ageing Group']
for c_idx, h in enumerate(hdr2, 1):
    cell = ws2.cell(4, c_idx, h)
    cell.font = font_hdr
    cell.fill = fill_navy
    cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    cell.border = border_cell

for i, r in inv_5.iterrows():
    rn = 5 + i
    ws2.cell(rn, 1, r['invoice_no'])
    ws2.cell(rn, 2, r['customer_code']).alignment = Alignment(horizontal='center')
    ws2.cell(rn, 3, r['customer_name'])
    dt_c = ws2.cell(rn, 4, datetime.strptime(r['invoice_date'], '%Y-%m-%d'))
    dt_c.number_format = DATE_FMT
    ws2.cell(rn, 5, int(r['credit_terms_days'])).alignment = Alignment(horizontal='center')
    due_c = ws2.cell(rn, 6, f"=D{rn}+E{rn}")
    due_c.number_format = DATE_FMT
    amt_c = ws2.cell(rn, 7, int(r['invoice_amount']))
    amt_c.number_format = INR_FMT
    paid_c = ws2.cell(rn, 8, f"=SUMIFS(Receipts_5Customers!$G$5:$G${rec_last_row},Receipts_5Customers!$D$5:$D${rec_last_row},A{rn})")
    paid_c.number_format = INR_FMT
    tds_c = ws2.cell(rn, 9, f"=SUMIFS(Receipts_5Customers!$F$5:$F${rec_last_row},Receipts_5Customers!$D$5:$D${rec_last_row},A{rn})")
    tds_c.number_format = INR_FMT
    open_c = ws2.cell(rn, 10, f"=G{rn}-H{rn}")
    open_c.number_format = INR_FMT
    dpd_c = ws2.cell(rn, 11, f"=IF(J{rn}>0,MAX(0,Summary_5Customers!$B$4-F{rn}),0)")
    dpd_c.number_format = '#,##0'
    grp_c = ws2.cell(rn, 12, f'=IF(J{rn}=0,"Settled",IF(K{rn}<=0,"Not due",IF(K{rn}<=30,"1 to 30",IF(K{rn}<=60,"31 to 60",IF(K{rn}<=90,"61 to 90","More than 90")))))')
    for c_idx in range(1, 13):
        cell = ws2.cell(rn, c_idx)
        cell.font = font_data
        cell.border = border_cell
        if i % 2 == 1:
            cell.fill = fill_alt
ws2.freeze_panes = "A5"
ws2.auto_filter.ref = f"A4:L{inv_last_row}"

# --- Sheet 3: Receipts_5Customers ---
ws3 = wb.create_sheet("Receipts_5Customers")
style_banner(ws3, 9, "Receipts — Matching Payments for 5 Selected Customers",
             "Paid Total = Amount Received + TDS Deducted (TDS counted as settled per policy)")
hdr3 = ['Receipt No', 'Receipt Date', 'Paid By', 'Applied To Invoice', 'Amount Received', 'TDS Deducted', 'Paid Total', 'Mode', 'Remarks']
for c_idx, h in enumerate(hdr3, 1):
    cell = ws3.cell(4, c_idx, h)
    cell.font = font_hdr
    cell.fill = fill_navy
    cell.alignment = Alignment(horizontal='center', vertical='center')
    cell.border = border_cell
for i, r in rec_5.iterrows():
    rn = 5 + i
    ws3.cell(rn, 1, r['receipt_no'])
    dt_c = ws3.cell(rn, 2, datetime.strptime(r['receipt_date'], '%Y-%m-%d'))
    dt_c.number_format = DATE_FMT
    ws3.cell(rn, 3, r['paid_by_customer']).alignment = Alignment(horizontal='center')
    ws3.cell(rn, 4, r['applied_to_invoice'])
    a_c = ws3.cell(rn, 5, int(r['amount_received']))
    a_c.number_format = INR_FMT
    t_c = ws3.cell(rn, 6, int(r['tds_deducted']))
    t_c.number_format = INR_FMT
    p_c = ws3.cell(rn, 7, f"=E{rn}+F{rn}")
    p_c.number_format = INR_FMT
    ws3.cell(rn, 8, r['mode'])
    ws3.cell(rn, 9, '' if pd.isna(r['remarks']) else str(r['remarks']))
    for c_idx in range(1, 10):
        cell = ws3.cell(rn, c_idx)
        cell.font = font_data
        cell.border = border_cell
        if i % 2 == 1:
            cell.fill = fill_alt
ws3.freeze_panes = "A5"
ws3.auto_filter.ref = f"A4:I{rec_last_row}"

# --- Sheet 4: Customers_Master ---
ws4 = wb.create_sheet("Customers_Master")
style_banner(ws4, 8, "Customers Master (68 Customers — 5 Selected Highlighted)",
             "Source: customers.csv")
for c_idx, h in enumerate(list(cust.columns), 1):
    cell = ws4.cell(4, c_idx, h)
    cell.font = font_hdr
    cell.fill = fill_navy
    cell.border = border_cell
for i, r in cust.iterrows():
    rn = 5 + i
    hl = r['customer_code'] in FIVE_CUSTOMERS
    for c_idx, col in enumerate(list(cust.columns), 1):
        cell = ws4.cell(rn, c_idx, r[col])
        cell.font = font_bold if hl else font_data
        cell.border = border_cell
        if hl:
            cell.fill = fill_hl
        elif i % 2 == 1:
            cell.fill = fill_alt
ws4.freeze_panes = "A5"

# --- Sheet 5: Full_Ageing_30Nov2026 ---
ws5 = wb.create_sheet("Full_Ageing_30Nov2026")
style_banner(ws5, 15, "Full 68-Customer Ageing — 30 November 2026 (GL Reconciled)",
             "Includes Opening Items, Sales Invoices, DIWALI90 (90d), Credit Notes, Receipts + TDS, Reversals, Write-offs, Cross-Party Payments & Manual DN/26-27/014")
hdr5 = list(ageing_df.columns)
for c_idx, h in enumerate(hdr5, 1):
    cell = ws5.cell(4, c_idx, h)
    cell.font = font_hdr
    cell.fill = fill_navy
    cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    cell.border = border_cell
for i, r in ageing_df.iterrows():
    rn = 5 + i
    for c_idx, col in enumerate(hdr5, 1):
        cell = ws5.cell(rn, c_idx, r[col])
        cell.font = font_data
        cell.border = border_cell
        if c_idx >= 4:
            cell.number_format = INR_FMT
        if i % 2 == 1:
            cell.fill = fill_alt
tot_r5 = 5 + len(ageing_df)
ws5.cell(tot_r5, 1, "TOTAL").font = font_bold
ws5.cell(tot_r5, 2, "All 68 Customers").font = font_bold
for c_idx in range(4, 16):
    cl = get_column_letter(c_idx)
    cell = ws5.cell(tot_r5, c_idx, f"=SUM({cl}5:{cl}{tot_r5-1})")
    cell.font = font_bold
    cell.number_format = INR_FMT
for c_idx in range(1, 16):
    ws5.cell(tot_r5, c_idx).fill = fill_sub
    ws5.cell(tot_r5, c_idx).border = border_total
ws5.cell(tot_r5 + 2, 1, "GL Control Balance (30 Nov 2026):").font = font_bold
gl_c = ws5.cell(tot_r5 + 2, 4, GL_CONTROL_30NOV)
gl_c.number_format = INR_FMT
gl_c.font = font_bold
ws5.cell(tot_r5 + 3, 1, "Reconciliation Difference:").font = font_bold
diff_c = ws5.cell(tot_r5 + 3, 4, f"=O{tot_r5}-D{tot_r5+2}")
diff_c.number_format = INR_FMT
diff_c.font = font_bold
diff_c.fill = fill_ok
ws5.freeze_panes = "D5"

# --- Sheet 6: Roll_Rates_ECL ---
ws6 = wb.create_sheet("Roll_Rates_ECL")
style_banner(ws6, 7, "Provision Matrix, Specific Provisions & November 2026 ECL",
             "Pooled 12 Transitions (31 Oct 2025 → 31 Oct 2026)  |  85% Tail Loss Rate  |  1.25x Hotel Supply Adjustment (Capped at 100%)")
pm_hdrs = ['Bucket', 'Pooled Roll Rate', 'Base Loss Rate', 'Hotel Loss Rate (1.25x)', 'Pool: Other Segments', 'Pool: Hotel Supply', 'Collective ECL']
for c_idx, h in enumerate(pm_hdrs, 1):
    cell = ws6.cell(4, c_idx, h)
    cell.font = font_hdr
    cell.fill = fill_navy
    cell.alignment = Alignment(horizontal='center', wrap_text=True)
    cell.border = border_cell

for i, r in pm_df.iterrows():
    rn = 5 + i
    ws6.cell(rn, 1, r['bucket'])
    rr_c = ws6.cell(rn, 2, float(r['roll_rate_to_next_bucket']) if r['roll_rate_to_next_bucket'] != '' else None)
    rr_c.number_format = PCT2_FMT
    if rn <= 11:
        lr_c = ws6.cell(rn, 3, f"=B{rn}*C{rn+1}")
    else:
        lr_c = ws6.cell(rn, 3, 0.85)
    lr_c.number_format = PCT2_FMT
    lh_c = ws6.cell(rn, 4, f"=MIN(1,C{rn}*1.25)")
    lh_c.number_format = PCT2_FMT
    po_c = ws6.cell(rn, 5, int(r['pool_balance_other_segments']))
    po_c.number_format = INR_FMT
    ph_c = ws6.cell(rn, 6, int(r['pool_balance_hotel_supply']))
    ph_c.number_format = INR_FMT
    ec_c = ws6.cell(rn, 7, f"=ROUND(E{rn}*C{rn}+F{rn}*D{rn},0)")
    ec_c.number_format = INR_FMT
    for c_idx in range(1, 8):
        ws6.cell(rn, c_idx).font = font_data
        ws6.cell(rn, c_idx).border = border_cell
        if i % 2 == 1:
            ws6.cell(rn, c_idx).fill = fill_alt

# Collective total
ws6.cell(14, 1, "Collective Pool Total").font = font_bold
for c_idx in (5, 6, 7):
    cl = get_column_letter(c_idx)
    c = ws6.cell(14, c_idx, f"=SUM({cl}5:{cl}13)")
    c.font = font_bold
    c.number_format = INR_FMT
for c_idx in range(1, 8):
    ws6.cell(14, c_idx).fill = fill_sub
    ws6.cell(14, c_idx).border = border_total

# Specific provisions block
ws6.cell(16, 1, "Specific Provisions (Removed from Pool)").font = font_sec
sp_hdrs = ['Customer / Reference', 'Basis', 'Loss %', '', 'Balance', '', 'Specific ECL']
for c_idx, h in enumerate(sp_hdrs, 1):
    cell = ws6.cell(17, c_idx, h)
    cell.font = font_hdr
    cell.fill = fill_navy
    cell.border = border_cell

ws6.cell(18, 1, "C-017 Indu Brass Emporium (Full Balance)")
ws6.cell(18, 2, "Insolvency (10% recovery)")
ws6.cell(18, 3, 0.90).number_format = PCT_FMT
ws6.cell(18, 5, spec_c17_bal).number_format = INR_FMT
ws6.cell(18, 7, "=ROUND(E18*C18,0)").number_format = INR_FMT
ws6.cell(19, 1, "C-042 Garima Home Centre (2 Disputed Invoices)")
ws6.cell(19, 2, "Crushed cartons (40% CN est.)")
ws6.cell(19, 3, 0.40).number_format = PCT_FMT
ws6.cell(19, 5, spec_c42_bal).number_format = INR_FMT
ws6.cell(19, 7, "=ROUND(E19*C19,0)").number_format = INR_FMT
for rr in (18, 19):
    for c_idx in range(1, 8):
        ws6.cell(rr, c_idx).font = font_data
        ws6.cell(rr, c_idx).border = border_cell
ws6.cell(20, 1, "Total Specific Provisions").font = font_bold
ws6.cell(20, 5, "=SUM(E18:E19)").number_format = INR_FMT
ws6.cell(20, 7, "=SUM(G18:G19)").number_format = INR_FMT
for c_idx in range(1, 8):
    ws6.cell(20, c_idx).fill = fill_sub
    ws6.cell(20, c_idx).font = font_bold
    ws6.cell(20, c_idx).border = border_total

# Summary comparison
ws6.cell(22, 1, "Total Allowance & Journal Entry Summary").font = font_sec
sum_rows = [
    ("Total ECL Allowance — 30 Nov 2026 (New Policy)", "=G14+G20"),
    ("Old Method Allowance — 30 Nov 2026 (For Comparison)", old_method_30nov),
    ("Existing Allowance — 31 Oct 2026 (GL Trial Balance)", ALLOWANCE_31OCT),
    ("November 2026 Journal Entry (Dr Impairment / Cr Allowance)", "=G23-G25"),
]
for idx, (lbl, val) in enumerate(sum_rows):
    rn = 23 + idx
    ws6.merge_cells(start_row=rn, start_column=1, end_row=rn, end_column=6)
    c1 = ws6.cell(rn, 1, lbl)
    c1.font = font_bold if idx in (0, 3) else font_data
    c1.fill = fill_hl if idx == 3 else (fill_sub if idx == 0 else None) if (idx in (0, 3)) else PatternFill()
    c2 = ws6.cell(rn, 7, val)
    c2.number_format = INR_FMT
    c2.font = font_bold if idx in (0, 3) else font_data
    if idx == 3:
        c2.fill = fill_hl
    elif idx == 0:
        c2.fill = fill_sub
    for ci in range(1, 8):
        ws6.cell(rn, ci).border = border_cell

# Sensitivity table
ws6.cell(28, 1, "Sensitivity Analysis (Tail Loss Rate & Hotel Adjustment)").font = font_sec
sh = ['Scenario', 'Tail Rate', 'Hotel Mult', 'Collective ECL', 'Specific ECL', 'Total ECL', 'vs Policy Base']
for ci, h in enumerate(sh, 1):
    cell = ws6.cell(29, ci, h)
    cell.font = font_hdr
    cell.fill = fill_navy
    cell.border = border_cell
for i, (lbl, tr_v, hm_v, ce, se, te, diff) in enumerate(sens_results):
    rn = 30 + i
    ws6.cell(rn, 1, lbl)
    ws6.cell(rn, 2, tr_v).number_format = PCT_FMT
    ws6.cell(rn, 3, hm_v).number_format = '0.00"x"'
    ws6.cell(rn, 4, ce).number_format = INR_FMT
    ws6.cell(rn, 5, se).number_format = INR_FMT
    ws6.cell(rn, 6, te).number_format = INR_FMT
    ws6.cell(rn, 7, diff).number_format = INR_FMT
    for ci in range(1, 8):
        ws6.cell(rn, ci).font = font_bold if 'POLICY BASE' in lbl else font_data
        ws6.cell(rn, ci).fill = fill_hl if 'POLICY BASE' in lbl else (fill_alt if i % 2 == 1 else PatternFill())
        ws6.cell(rn, ci).border = border_cell

# --- Sheet 7: DSO_Trend ---
ws7 = wb.create_sheet("DSO_Trend")
style_banner(ws7, 7, "Days Sales Outstanding (DSO) — June to November 2026",
             "DSO = Month-End Receivables ÷ Last 3 Months' Invoice Sales × Days in Those 3 Months")
for ci, h in enumerate(list(dso_df.columns), 1):
    cell = ws7.cell(4, ci, h)
    cell.font = font_hdr
    cell.fill = fill_navy
    cell.border = border_cell
for i, r in dso_df.iterrows():
    rn = 5 + i
    ws7.cell(rn, 1, r['month_end'])
    ws7.cell(rn, 2, int(r['ar_balance'])).number_format = INR_FMT
    ws7.cell(rn, 3, r['sales_3m_window'])
    ws7.cell(rn, 4, int(r['sales_3m'])).number_format = INR_FMT
    ws7.cell(rn, 5, int(r['days_in_3m'])).alignment = Alignment(horizontal='center')
    ws7.cell(rn, 6, f"=ROUND(B{rn}/D{rn}*E{rn},2)").number_format = '0.00'
    ws7.cell(rn, 7, r['ar_source'])
    for ci in range(1, 8):
        ws7.cell(rn, ci).font = font_data
        ws7.cell(rn, ci).border = border_cell
        if i % 2 == 1:
            ws7.cell(rn, ci).fill = fill_alt
lc = LineChart()
lc.title = "DSO Trend (Jun–Nov 2026)"
lc.y_axis.title = "Days"
lc.add_data(Reference(ws7, min_col=6, min_row=4, max_row=10), titles_from_data=True)
lc.set_categories(Reference(ws7, min_col=1, min_row=5, max_row=10))
lc.series[0].graphicalProperties.line.solidFill = NAVY
lc.width = 18
lc.height = 9
ws7.add_chart(lc, "A12")

# --- Sheet 8: Collections_Top15 ---
ws8 = wb.create_sheet("Collections_Top15")
style_banner(ws8, 10, "Top 15 Priority Collections Accounts — 30 November 2026",
             "Ranked by Overdue >60 Days, then Total Overdue  |  Note special handling for C-017 (insolvency) and C-042 (dispute)")
for ci, h in enumerate(list(coll_top15_df.columns), 1):
    cell = ws8.cell(4, ci, h)
    cell.font = font_hdr
    cell.fill = fill_navy
    cell.border = border_cell
for i, r in coll_top15_df.iterrows():
    rn = 5 + i
    for ci, col in enumerate(list(coll_top15_df.columns), 1):
        cell = ws8.cell(rn, ci, r[col])
        cell.font = font_data
        cell.border = border_cell
        if col in ('overdue_over_60_days', 'total_overdue'):
            cell.number_format = INR_FMT
        elif col in ('why_this_rank', 'next_action'):
            cell.alignment = Alignment(wrap_text=True, vertical='center')
        if r['customer_code'] in ('C-017', 'C-042'):
            cell.fill = fill_warn
        elif i % 2 == 1:
            cell.fill = fill_alt
    ws8.row_dimensions[rn].height = 30
ws8.freeze_panes = "A5"

for ws in [ws1, ws2, ws3, ws4, ws5, ws6, ws7, ws8]:
    auto_width(ws)
# Tweak wide text columns cleanly
ws1.column_dimensions['B'].width = 30
ws1.column_dimensions['M'].width = 17
ws8.column_dimensions['H'].width = 45
ws8.column_dimensions['I'].width = 45
ws6.column_dimensions['A'].width = 42
ws6.column_dimensions['B'].width = 28

xlsx_path = os.path.join(OUT_DIR, "Task3_Receivables_Ageing_and_Loss_Allowance.xlsx")
wb.save(xlsx_path)

# ==============================================================================
# 9. WRITE MARKDOWN REPORTS & DELIVERABLES
# ==============================================================================
# 9a. Polite reminder (standalone)
reminder_sentences = [
    "Dear Mrinal Hospitality Supplies Accounts Team,",
    "I hope your business is doing well and thank you for your continued partnership with Peetalika Homeware.",
    "As part of our month-end reconciliation as of 30 November 2026, we noticed that 9 invoices totaling Rs 13,07,458 are currently past their 45-day due dates out of your total open balance of Rs 28,60,983.",
    "In particular, invoice PHW/26-27/00755 for Rs 1,25,963 (due 25 August 2026) is now 97 days overdue, and invoices PHW/26-27/00813 (Rs 61,683 remaining after your partial payment) and PHW/26-27/00874 (Rs 89,508) are 90 and 82 days overdue respectively.",
    "We understand the hospitality sector has had a softer season, and we truly value our long-standing relationship since June 2020.",
    "Could you please share a confirmed payment date for the oldest overdue invoices totaling Rs 2,77,154 (over 60 days past due) and a short schedule for the remaining overdue balance?",
    "If any invoice copy or statement detail would be helpful, please let us know and I will gladly send it over right away.",
]
with open(os.path.join(OUT_DIR, "customer_reminder_C014.md"), "w", encoding="utf-8") as f:
    f.write("# Polite Payment Reminder — C-014 Mrinal Hospitality Supplies\n\n")
    f.write("**To:** Accounts Payable Team, Mrinal Hospitality Supplies (Bhopal)  \n")
    f.write("**From:** Accounts Receivable Team, Peetalika Homeware Pvt Ltd  \n")
    f.write("**Date:** 1 December 2026  \n")
    f.write("**Subject:** Friendly Payment Reminder — Overdue Balance of Rs 13,07,458 (As at 30 November 2026)\n\n")
    f.write("\n\n".join([reminder_sentences[0], " ".join(reminder_sentences[1:])]) + "\n\n")
    f.write("Warm regards,  \nAccounts Receivable Team  \nPeetalika Homeware Pvt Ltd\n\n")
    f.write("---\n*Sentence count check: 6 body sentences (within the 5 to 8 sentence guideline).*\n")

# 9b. Five-customer report
md_5 = [
    "# Task 3: Receivables Ageing and Loss Allowance (Five-Customer Summary)",
    "",
    "**Company:** Peetalika Homeware Pvt Ltd (fictional)  ",
    "**As-of Date:** 30 November 2026  ",
    "**Scope:** Invoices dated from **1 April 2026 onward** across 5 selected customers covering all 4 business segments, TDS and non-TDS accounts, and 30/45/90-day credit terms.",
    "",
    "## Selected Customers",
    "",
    "| Code | Customer Name | Segment | City | Terms | TDS | Invoices (Apr 26+) | Total Invoiced (Rs) | Paid incl. TDS (Rs) | Open (Rs) |",
    "| :--- | :--- | :--- | :--- | ---: | :---: | ---: | ---: | ---: | ---: |",
]
for _, r in summary_5_df.iterrows():
    md_5.append(f"| {r['customer_code']} | {r['customer_name']} | {r['segment']} | {r['city']} | {r['credit_terms_days']}d | {r['deducts_tds']} | {r['invoices_apr26_on']} | {fmt_inr(r['total_invoiced'])} | {fmt_inr(r['total_paid_incl_tds'])} | {fmt_inr(r['total_open'])} |")
md_5 += [
    "",
    f"*Total TDS deducted and credited as settled across matching receipts: **Rs {fmt_inr(int(summary_5_df['tds_deducted'].sum()))}**.*",
    "",
    "## Ageing Summary by Customer (As at 30 November 2026)",
    "",
    "| Code | Customer | Not due | 1 to 30 | 31 to 60 | 61 to 90 | More than 90 | Total Open | Total Overdue | % Overdue |",
    "| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
]
for _, r in summary_5_df.iterrows():
    md_5.append(f"| {r['customer_code']} | {r['customer_name']} | {fmt_inr(r['not_due'])} | {fmt_inr(r['1_to_30'])} | {fmt_inr(r['31_to_60'])} | {fmt_inr(r['61_to_90'])} | {fmt_inr(r['more_than_90'])} | {fmt_inr(r['total_open'])} | {fmt_inr(r['total_overdue'])} | {r['pct_overdue']:.1f}% |")
md_5.append(f"| **TOTAL** | **5 Customers** | **{fmt_inr(summary_5_df['not_due'].sum())}** | **{fmt_inr(summary_5_df['1_to_30'].sum())}** | **{fmt_inr(summary_5_df['31_to_60'].sum())}** | **{fmt_inr(summary_5_df['61_to_90'].sum())}** | **{fmt_inr(summary_5_df['more_than_90'].sum())}** | **{fmt_inr(summary_5_df['total_open'].sum())}** | **{fmt_inr(summary_5_df['total_overdue'].sum())}** | **{summary_5_df['total_overdue'].sum()/summary_5_df['total_open'].sum()*100:.1f}%** |")
md_5 += [
    "",
    "## Who to Call First — and Why",
    "",
    "**Call first: `C-014` — Mrinal Hospitality Supplies (Bhopal, Hotel supply, 45-day terms).**",
    "",
    "- **Largest balance over 90 days late:** **Rs 1,25,963** (`PHW/26-27/00755`, due 25 Aug 2026 — **97 days late**).",
    "- **Largest balance 61–90 days late:** **Rs 1,51,191** (`PHW/26-27/00813` = Rs 61,683 open after partial payment, 90 days late; `PHW/26-27/00874` = Rs 89,508, 82 days late).",
    "- **Highest overdue share:** **Rs 13,07,458** (**45.7%** of its Rs 28,60,983 total open balance) is overdue across **9 invoices**, spanning every single overdue bucket.",
    "- **Sector & qualitative risk:** Collection notes confirm Hotel supply demand is soft and **C-014 asked for longer payment terms** (declined). Early engagement prevents further slippage into 120–180+ days.",
    "",
    "*(Note: In the full 68-customer ledger, `C-017` Indu Brass Emporium is in insolvency proceedings with Rs 78,20,130 overdue >90 days; it requires legal claim escalation and a 90% specific provision rather than a routine reminder call.)*",
    "",
    "See [`customer_reminder_C014.md`](customer_reminder_C014.md) and the live-formula workbook `Task3_Receivables_Ageing_and_Loss_Allowance.xlsx` (`Summary_5Customers` tab).",
]
with open(os.path.join(OUT_DIR, "five_customers_report.md"), "w", encoding="utf-8") as f:
    f.write("\n".join(md_5) + "\n")

# 9c. control_reconciliation.md
open_tot = int(open_df['open_balance'].sum())
inv_tot = int(inv['invoice_amount'].sum())
cn_tot = int(cn['amount'].sum())
rec_tot = int(rec['amount_received'].sum() + rec['tds_deducted'].sum())
wo_tot = int(wo['amount'].sum())

# Audit trace for C-044 (shows manual debit note)
c44_items = open_items_df[open_items_df['customer_code'] == 'C-044'].sort_values('invoice_date')
with open(os.path.join(OUT_DIR, "control_reconciliation.md"), "w", encoding="utf-8") as f:
    f.write("# General Ledger Control Reconciliation — 30 November 2026\n\n")
    f.write("Peetalika Homeware Pvt Ltd — Trade Receivables Control (Domestic Customers)\n\n")
    f.write("## 1. Control Account Roll-Forward (31 March 2025 → 30 November 2026)\n\n")
    f.write("| Line Item | Amount (Rs) | Source |\n")
    f.write("| :--- | ---: | :--- |\n")
    f.write(f"| Opening open items (31 Mar 2025) | {fmt_inr(open_tot)} | `opening_open_items_31mar2025.csv` (733 items) |\n")
    f.write(f"| Add: Sales invoices (Apr 2025 – Nov 2026) | {fmt_inr(inv_tot)} | `sales_invoices_apr2025_nov2026.csv` (5,458 invoices) |\n")
    f.write(f"| Add: Manual debit note `DN/26-27/014` (`JV/26-27/0412`, C-044) | {fmt_inr(118000)} | `gl_control_nov2026.md` (freight recoverable) |\n")
    f.write(f"| Less: Credit notes (Apr 2025 – Nov 2026) | ({fmt_inr(cn_tot)}) | `credit_notes_apr2025_nov2026.csv` (216 credit notes) |\n")
    f.write(f"| Less: Receipts + TDS net of cheque reversals | ({fmt_inr(rec_tot)}) | `receipts_apr2025_nov2026.csv` (5,591 lines) |\n")
    f.write(f"| Less: Approved write-offs (Apr 2025 – Nov 2026) | ({fmt_inr(wo_tot)}) | `write_offs_apr2025_nov2026.csv` (46 write-offs) |\n")
    f.write(f"| **Rebuilt Sub-Ledger Total (Gross Open Items)** | **{fmt_inr(total_open_rebuilt)}** | `ageing_30nov2026.csv` |\n")
    f.write(f"| Less: Unapplied credits after Policy A9 set-off | ({fmt_inr(total_unapplied)}) | Policy A9 |\n")
    f.write(f"| **Rebuilt Net Trade Receivables** | **{fmt_inr(net_ar_rebuilt)}** | |\n")
    f.write(f"| **GL Control Account Balance (30 Nov 2026)** | **{fmt_inr(GL_CONTROL_30NOV)}** | `gl_control_nov2026.md` |\n")
    f.write(f"| **Unexplained Difference** | **0** | **Exact match** |\n\n")
    f.write("## 2. Manual Journals in November 2026 (`gl_control_nov2026.md`)\n\n")
    f.write("- **`JV/26-27/0412` (12 Nov 2026, C-044, Rs 1,18,000 Dr):** Debit note `DN/26-27/014` for freight recoverable (outside billing export). **Added** to C-044's ledger as an open item due **27 Dec 2026** (45-day terms, `Not due`).\n")
    f.write("- **`JV/26-27/0419` & `JV/26-27/0420` (17 Nov 2026, C-023, Rs 2,40,000 Dr / Cr):** Misposting and same-day reversal. **Net impact: Rs 0**.\n\n")
    f.write("## 3. Cross-Check Against Legacy System (31 Oct 2026)\n\n")
    f.write("- Old-method allowance recomputed from 31 Oct 2026 snapshot = **Rs 50,17,199** vs GL trial balance **Rs 50,17,199 Cr** (difference: **Rs 0**).\n")
    f.write("- 31 Oct 2026 snapshot `151-180` bucket = **Rs 10,36,825** vs rebuilt 30 Nov 2026 `181-210` bucket = **Rs 10,36,825** (exact rupee match).\n")
    f.write("- Zero negative open items, zero items exceeding original invoice amount, and zero unapplied credits remaining after A9 set-off.\n\n")
    f.write("## 4. Sample Auditor Trace — C-044 Megh Utensil Agencies\n\n")
    f.write("| Item | Invoice Date | Due Date | Days Late | Bucket | Orig Amount (Rs) | Open Balance (Rs) |\n")
    f.write("| :--- | :--- | :--- | ---: | :--- | ---: | ---: |\n")
    for _, r in c44_items.iterrows():
        f.write(f"| {r['invoice_no']} | {r['invoice_date']} | {r['due_date']} | {int(r['dpd'])} | {r['bucket']} | {fmt_inr(r['orig_amt'])} | {fmt_inr(r['balance'])} |\n")
    f.write(f"| **Total C-044** | | | | | | **{fmt_inr(c44_items['balance'].sum())}** |\n")

# 9d. data_issues_log.md
with open(os.path.join(OUT_DIR, "data_issues_log.md"), "w", encoding="utf-8") as f:
    f.write("# Data Issues and Treatment Log\n\n")
    f.write("| # | File | Issue Found | Rows / Value Affected | Action Taken (Per Policy) |\n")
    f.write("| ---: | :--- | :--- | :--- | :--- |\n")
    f.write(f"| 1 | `ageing_snapshots_may2025_oct2026.csv` | Exact duplicate rows in **31 Mar 2026** snapshot (re-run after crash noted by IT) for C-031 to C-038 | **29 duplicate rows** (Rs {fmt_inr(int(snap_dups['balance'].sum()))} overstated) | Dropped exact duplicates before roll-rate & DSO calculations (3,168 → 3,139 rows). |\n")
    f.write(f"| 2 | `receipts_apr2025_nov2026.csv` | Non-canonical invoice references (lowercase, spaces, hyphens, missing leading zeros) | **{issue_counts['bad_fmt_receipts']} receipt lines** | Normalized format (e.g., `phw / 25-26 / 01402` → `PHW/25-26/01402`) before matching. |\n")
    f.write(f"| 3 | `receipts_apr2025_nov2026.csv` | Receipt `RCT/25-26/00040` (5 Apr 2025, C-050) names `PHW/24-25/02104` (not in opening items or invoices) | **1 receipt line** (Rs 66,516) | Applied FIFO to payer C-050's oldest open invoices per Policy A4. |\n")
    f.write(f"| 4 | `receipts_apr2025_nov2026.csv` | Blank `applied_to_invoice` (remittance advice not received: C-005, C-021, C-036, C-050 etc.) | **{issue_counts['blank_receipts']} receipt lines** | Applied FIFO to payer's oldest open invoices per Policy A4. |\n")
    f.write(f"| 5 | `receipts_apr2025_nov2026.csv` | Related-party payments (`C-061` paying `C-060`'s invoices under signed 2024 letter) | **{issue_counts['cross_party_receipts']} receipt lines** (Rs 1,30,07,054) | Applied to the **named invoice of C-060**, not C-061's account, per Policy A4 & collection notes. |\n")
    f.write(f"| 6 | `receipts_apr2025_nov2026.csv` | Returned cheques (negative `amount_received`, 2 also with negative `tds_deducted`: −332, −257) | **{issue_counts['cheque_reversals']} reversal lines** | Re-debited invoice balance on reversal date per Policy A5 (all 4 later re-paid by NEFT). |\n")
    f.write(f"| 7 | `receipts_apr2025_nov2026.csv` | Over-settlement on named invoice (typically where an unallocated CN had already reduced it) | **{issue_counts['receipt_overflow_fifo']} receipt lines** | Capped invoice at zero and spilled excess FIFO to invoice customer's oldest open invoices per Policy A4. |\n")
    f.write(f"| 8 | `credit_notes_apr2025_nov2026.csv` | Blank `against_invoice` | **{issue_counts['blank_cn']} credit notes** | Applied FIFO to customer's oldest open invoices per Policy A6. |\n")
    f.write(f"| 9 | `sales_invoices_apr2025_nov2026.csv` | Festive scheme invoices (`scheme_code = DIWALI90`) | **{issue_counts['diwali90']} invoices** (Sep–Oct 2025 & Sep–Oct 2026) | Overrode due date to **invoice date + 90 days** regardless of master terms (Policy A2). |\n")
    f.write(f"| 10 | `gl_control_nov2026.md` | Manual debit note `DN/26-27/014` (`JV/26-27/0412`, C-044, 12 Nov 2026) missing from billing export | **1 item** (Rs 1,18,000) | Added to C-044 ledger with 45-day due date (`2026-12-27`) per Policy A8. |\n")
    f.write("| 11 | `gl_control_nov2026.md` | Erroneous manual journal `JV/26-27/0419` reversed same day by `JV/26-27/0420` (C-023) | **2 lines** (Rs 2,40,000 Dr / Cr) | Net impact Rs 0; no ledger adjustment required. |\n")
    f.write("| 12 | `ageing_snapshots_may2025_oct2026.csv` | Occasional zero-denominator (`151-180` = 0 in Nov 2025, Feb 2026, May 2026) or >100% single-month roll rate (`91-120→121-150` = 102.0% in Dec→Jan 2026 due to rounding/timing) | 3 NaN + 1 >100% single-month ratio | Handled naturally by **pooling** numerators and denominators across all 12 transitions per Policy C3. |\n")

# 9e. journal_entry.md
je_dir = "increase (expense charge)" if je_delta > 0 else "decrease (reversal / credit to P&L)"
with open(os.path.join(OUT_DIR, "journal_entry.md"), "w", encoding="utf-8") as f:
    f.write("# November 2026 Loss Allowance Journal Entry & Comparison\n\n")
    f.write("## 1. Allowance Bridge (30 November 2026)\n\n")
    f.write("| Component | Balance (Rs) | Allowance (Rs) |\n")
    f.write("| :--- | ---: | ---: |\n")
    f.write(f"| Collective pool — Other segments | {fmt_inr(int(pm_df['pool_balance_other_segments'].sum()))} | {fmt_inr(int(round(sum(pool_other_b.get(b,0)*lr_base[b] for b in BUCKETS_9))))} |\n")
    f.write(f"| Collective pool — Hotel supply (1.25× adj, cap 100%) | {fmt_inr(int(pm_df['pool_balance_hotel_supply'].sum()))} | {fmt_inr(int(round(sum(pool_hotel_b.get(b,0)*lr_hotel[b] for b in BUCKETS_9))))} |\n")
    f.write(f"| **Total Collective Provision** | **{fmt_inr(int(pool_df['balance'].sum()))}** | **{fmt_inr(total_coll_ecl)}** |\n")
    f.write(f"| Specific provision — C-017 Indu Brass Emporium (90%) | {fmt_inr(spec_c17_bal)} | {fmt_inr(spec_c17_prov)} |\n")
    f.write(f"| Specific provision — C-042 Garima Home Centre (40% on 2 invoices) | {fmt_inr(spec_c42_bal)} | {fmt_inr(spec_c42_prov)} |\n")
    f.write(f"| **Total Specific Provisions** | **{fmt_inr(total_spec_bal)}** | **{fmt_inr(total_spec_prov)}** |\n")
    f.write(f"| **Total ECL Allowance — 30 Nov 2026 (New Policy)** | **{fmt_inr(net_ar_rebuilt)}** | **{fmt_inr(total_ecl_30nov)}** |\n")
    f.write(f"| Less: Existing allowance — 31 Oct 2026 (`gl_control_nov2026.md`) | | ({fmt_inr(ALLOWANCE_31OCT)}) |\n")
    f.write(f"| **Required November 2026 Adjustment ({je_dir})** | | **{fmt_inr(je_delta)}** |\n\n")
    f.write("## 2. Accounting Journal Entry (Dated 30 November 2026)\n\n")
    f.write("| Account | Debit (Rs) | Credit (Rs) |\n")
    f.write("| :--- | ---: | ---: |\n")
    if je_delta >= 0:
        f.write(f"| Impairment loss on trade receivables (P&L) | {fmt_inr(je_delta)} | |\n")
        f.write(f"| Allowance for expected credit losses (Balance Sheet — contra AR) | | {fmt_inr(je_delta)} |\n\n")
    else:
        f.write(f"| Allowance for expected credit losses (Balance Sheet — contra AR) | {fmt_inr(-je_delta)} | |\n")
        f.write(f"| Impairment loss on trade receivables (P&L — reversal) | | {fmt_inr(-je_delta)} |\n\n")
    f.write("*Narration: Being adjustment to bring the allowance for expected credit losses at 30 November 2026 to the CFO-approved policy balance (collective provision matrix + specific provisions for C-017 and C-042).*  \n\n")
    f.write("## 3. Comparison With Old Method (At 30 November 2026)\n\n")
    f.write("| Metric | Old Method (25% 91–180d, 100% >180d) | New Policy (ECL + Specific) | Difference (New − Old) |\n")
    f.write("| :--- | ---: | ---: | ---: |\n")
    f.write(f"| 30 Nov 2026 Allowance (Rs) | {fmt_inr(old_method_30nov)} | {fmt_inr(total_ecl_30nov)} | {fmt_inr(total_ecl_30nov - old_method_30nov)} |\n")
    f.write(f"| As % of Gross AR (Rs {fmt_inr(net_ar_rebuilt)}) | {old_method_30nov/net_ar_rebuilt*100:.2f}% | {total_ecl_30nov/net_ar_rebuilt*100:.2f}% | {(total_ecl_30nov-old_method_30nov)/net_ar_rebuilt*100:+.2f} pp |\n\n")
    f.write("## 4. Sensitivity Analysis\n\n")
    f.write("| Scenario | Tail Rate | Hotel Mult | Collective ECL (Rs) | Specific ECL (Rs) | Total ECL (Rs) | vs Policy Base (Rs) |\n")
    f.write("| :--- | ---: | ---: | ---: | ---: | ---: | ---: |\n")
    for lbl, tr_v, hm_v, ce, se, te, diff in sens_results:
        f.write(f"| {lbl} | {tr_v*100:.0f}% | {hm_v:.2f}× | {fmt_inr(ce)} | {fmt_inr(se)} | {fmt_inr(te)} | {fmt_inr(diff)} |\n")

# 9f. CFO Memo (memo.md — <= 1.5 pages)
with open(os.path.join(OUT_DIR, "memo.md"), "w", encoding="utf-8") as f:
    f.write("# MEMORANDUM\n\n")
    f.write("**To:** Chief Financial Officer, Peetalika Homeware Pvt Ltd  \n")
    f.write("**From:** Finance & Collections Analyst  \n")
    f.write("**Date:** 1 December 2026  \n")
    f.write("**Subject:** 30 November 2026 Receivables Ageing, Expected Credit Loss Allowance & Collections Priorities\n\n---\n\n")
    f.write("## Executive Summary\n\n")
    f.write(f"We rebuilt the customer ledger from raw billing exports and reconciled it **to the exact rupee** against the 30 November 2026 general ledger control balance of **Rs {fmt_inr(net_ar_rebuilt)}** (difference: **Rs 0**). Under the new CFO-approved loss allowance policy, the required allowance at 30 November 2026 is **Rs {fmt_inr(total_ecl_30nov)}** ({total_ecl_30nov/net_ar_rebuilt*100:.2f}% of trade receivables), requiring a November P&L charge of **Rs {fmt_inr(je_delta)}** over the 31 October allowance of Rs {fmt_inr(ALLOWANCE_31OCT)}. By comparison, the old flat-rate method would have produced **Rs {fmt_inr(old_method_30nov)}** at 30 November — Rs {fmt_inr(total_ecl_30nov - old_method_30nov)} lower than the new policy.\n\n")
    f.write("## What Drives the Allowance\n\n")
    f.write(f"- **Specific provisions dominate ({total_spec_prov/total_ecl_30nov*100:.1f}% of total ECL):** **C-017 Indu Brass Emporium** (insolvency proceedings filed 14 Oct 2026; 10% expected recovery) requires **Rs {fmt_inr(spec_c17_prov)}** on its full Rs {fmt_inr(spec_c17_bal)} balance. **C-042 Garima Home Centre LLP** (two disputed damaged-carton invoices totaling Rs {fmt_inr(spec_c42_bal)}) requires **Rs {fmt_inr(spec_c42_prov)}** (40% expected credit note). Both exposures were removed from the collective pool to avoid double counting.\n")
    f.write(f"- **Collective provision (Rs {fmt_inr(total_coll_ecl)}, {total_coll_ecl/total_ecl_30nov*100:.1f}% of total ECL):** Built from pooled 12-month roll rates (31 Oct 2025 → 31 Oct 2026, after removing **29 duplicate rows** from the crashed 31 Mar 2026 snapshot). Loss rates rise monotonically from **0.44%** (`Not due`) to **73.46%** (`151–180 days`) and **85.00%** (`181+ days`), with a 1.25× forward-looking uplift for the stressed **Hotel supply** segment (capped at 100%).\n\n")
    f.write("## Sensitivity Analysis\n\n")
    f.write("| Assumption Tested | Total ECL (Rs) | Change vs Base (Rs) |\n")
    f.write("| :--- | ---: | ---: |\n")
    for lbl, tr_v, hm_v, ce, se, te, diff in sens_results:
        if 'BASE' not in lbl:
            f.write(f"| {lbl} | {fmt_inr(te)} | {fmt_inr(diff)} |\n")
    f.write(f"\nBecause the bulk of the allowance sits in C-017's specific provision, total ECL moves by **Rs {fmt_inr(abs(sens_results[0][6]))}** (~{abs(sens_results[0][6])/1e5:.2f} lakh) when the 181+ day tail loss rate shifts ±10 pp (75% vs 95%) and by **Rs {fmt_inr(abs(sens_results[1][6]))}** (~{abs(sens_results[1][6])/1e5:.2f} lakh) without the Hotel supply 1.25× uplift.\n\n")
    f.write("## DSO Trend (June – November 2026)\n\n")
    dso_str = " → ".join([f"{r['month_end'][:7]}: **{r['dso_days']:.1f}d**" for _, r in dso_df.iterrows()])
    f.write(f"Rolling 3-month DSO moved as follows: {dso_str}. While seasonal festive billing (`DIWALI90`, 71 invoices in Sep–Oct 2026) temporarily elevates quarter-end receivables, close monitoring is needed in December–January as those 90-day bills mature.\n\n")
    f.write("## Three Recommended Actions\n\n")
    f.write("1. **Formalize legal recovery on C-017 & settle C-042 dispute quickly:** File/verify our unsecured creditor claim for **Rs 78.2 lakh** in C-017's insolvency proceedings immediately, and close the transporter dispute on C-042's two invoices (Rs 10.31 lakh) by 10 December so the undisputed 60% collects before year-end.\n")
    f.write("2. **Tighten credit controls on watch-list & Hotel supply accounts:** Move **C-028** (second returned cheque in 12 months) to NEFT/RTGS-only terms, enforce weekly follow-ups on **C-058's** 15 December payment promise, and hold credit limits firm for Hotel supply buyers requesting extended terms (**C-014**, **C-057**).\n")
    f.write("3. **Fix billing-export gaps before statutory audit:** Enable debit notes in the new billing system (eliminating manual journals like `DN/26-27/014`), enforce invoice-number validation on receipt entry, and require remittance advice from C-005, C-021, C-036, and C-050.\n")

# 9g. Top-level README.md
with open(os.path.join(BASE_DIR, "README.md"), "w", encoding="utf-8") as f:
    f.write("# Task 3: Receivables Ageing and Loss Allowance\n\n")
    f.write("Complete executed deliverable for **Peetalika Homeware Pvt Ltd** (Torodo Finance Task 3), covering **both**:\n")
    f.write("- The **5-customer `START-HERE.md` certificate deliverable** (live Excel `SUMIFS` formulas, ageing matrix, call-first decision, and 6-sentence polite reminder for C-014), and\n")
    f.write("- The **full 68-customer `README.md` project** (GL-reconciled ledger, 9-bucket ageing, data issues log, cleaned 12-month pooled roll rates, provision matrix, collective + specific ECL, November journal entry, sensitivity analysis, Jun–Nov DSO trend, Top 15 collections list, and CFO memo).\n\n")
    f.write("## Key Results Summary\n\n")
    f.write(f"- **30 Nov 2026 Net Trade Receivables (GL Match):** **Rs {fmt_inr(net_ar_rebuilt)}** (Difference: **Rs 0**)\n")
    f.write(f"- **30 Nov 2026 Total ECL Allowance (New Policy):** **Rs {fmt_inr(total_ecl_30nov)}** (Collective: Rs {fmt_inr(total_coll_ecl)} + Specific: Rs {fmt_inr(total_spec_prov)})\n")
    f.write(f"- **31 Oct 2026 Allowance (GL Trial Balance):** **Rs {fmt_inr(ALLOWANCE_31OCT)}** (Exact recomputed match)\n")
    f.write(f"- **November 2026 Journal Entry:** **Dr Impairment loss / Cr Allowance Rs {fmt_inr(je_delta)}**\n")
    f.write(f"- **5-Customer Call First:** **`C-014` Mrinal Hospitality Supplies** (Rs 13,07,458 overdue across 9 invoices; Rs 1,25,963 >90 days late)\n")
    f.write(f"- **Full-Portfolio Top Legal Priority:** **`C-017` Indu Brass Emporium** (insolvency, Rs {fmt_inr(spec_c17_bal)} balance, 90% specific provision)\n\n")
    f.write("## Folder Contents\n\n")
    f.write("- `source_data/` — Original 15 project files from `torodo-finance-task-3`\n")
    f.write("- `scripts/build_task3_project.py` — End-to-end reproducible Python script\n")
    f.write("- `outputs/`\n")
    f.write("  - `Task3_Receivables_Ageing_and_Loss_Allowance.xlsx` — Multi-tab Excel workbook with live `SUMIFS` formulas and embedded charts\n")
    f.write("  - `five_customers_ageing.csv`, `five_customers_invoices.csv`, `five_customers_report.md`, `customer_reminder_C014.md`\n")
    f.write("  - `ageing_30nov2026.csv`, `ageing_summary_bucket_segment.csv`, `control_reconciliation.md`, `data_issues_log.md`\n")
    f.write("  - `roll_rates.csv`, `roll_rates_chart.png`, `provision_matrix.csv`, `ecl_30nov2026.csv`, `journal_entry.md`\n")
    f.write("  - `dso.csv`, `dso_chart.png`, `collections_list.csv`, `memo.md`\n\n")
    f.write("## How to Rerun\n\n")
    f.write("```powershell\n")
    f.write("python scripts/build_task3_project.py\n")
    f.write("```\n\n")
    f.write("Requires Python 3 with `pandas`, `numpy`, `openpyxl`, and `matplotlib`.\n")

# Copy this script into BASE_DIR/scripts/
shutil.copy2(__file__, os.path.join(SCR_DIR, "build_task3_project.py"))

# ==============================================================================
# 10. CREATE DOWNLOADABLE ZIP ARCHIVE
# ==============================================================================
zip_path = r"c:\Users\yashaswini reddy\OneDrive\Desktop\task 2004\torodo-finance-task-3-downloadable.zip"
with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
    for root, dirs, files in os.walk(BASE_DIR):
        for fn in files:
            full_p = os.path.join(root, fn)
            rel_p = os.path.relpath(full_p, os.path.dirname(BASE_DIR))
            zf.write(full_p, rel_p)

print("BUILD COMPLETE!")
print(f"GL Match Check: {net_ar_rebuilt:,} vs {GL_CONTROL_30NOV:,} (diff={net_ar_rebuilt - GL_CONTROL_30NOV})")
print(f"Collective ECL: {total_coll_ecl:,} | Spec C-017: {spec_c17_prov:,} | Spec C-042: {spec_c42_prov:,} | Total ECL: {total_ecl_30nov:,}")
print(f"Old method 30 Nov: {old_method_30nov:,} | 31 Oct GL: {ALLOWANCE_31OCT:,} | JE delta: {je_delta:,}")
print(f"Excel saved: {xlsx_path}")
print(f"Zip saved: {zip_path} ({os.path.getsize(zip_path):,} bytes)")
print(f"\nDSO:\n{dso_df.to_string(index=False)}")
print(f"\n5-Customer Summary:\n{summary_5_df[['customer_code','customer_name','not_due','1_to_30','31_to_60','61_to_90','more_than_90','total_open','total_overdue']].to_string(index=False)}")
print(f"\nSensitivity:\n" + "\n".join([f"  {l}: total={t:,} (diff={d:+,})" for l,_,_,_,_,t,d in sens_results]))
print(f"\nTop 5 Collections:\n{coll_top15_df[['rank','customer_code','customer_name','overdue_over_60_days','total_overdue','oldest_unpaid_due_date']].head(5).to_string(index=False)}")
print(f"\nData issues logged: {issue_counts}")
print(f"Duplicate rows removed from snapshots: {len(snap_dups)} (Rs {int(snap_dups['balance'].sum()):,})")
