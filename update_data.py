#!/usr/bin/env python3
"""Pull published Daily Market tab, validate, atomically write data.json and append history.
Use --csv file.csv to test offline without external requests.
"""
import csv, io, json, urllib.request, datetime, pathlib, sys, hashlib, argparse
ROOT=pathlib.Path(__file__).resolve().parent
URL='https://docs.google.com/spreadsheets/d/e/2PACX-1vQb-14w0moHzpHPQfsrZ8doUrIfJMmw2019w6YSLvGOaJjQYxxHW7xG5U-HMQHEu6J-elWNNoVu14Fp/pub?gid=980860521&single=true&output=csv'
EXPECTED=['مدیر منطقه','مدیر اجرایی','هدف سال','قرارداد ستادی','قرارداد فرانچایز','مجموع قرارداد','باقیمانده','قرارداد ستادی جدید','قرارداد فرانچایز جدید','فرانچایز در حال تکمیل','تحقق','تعهد تا پایان هفته','تعهد تا پایان آذر','مانده هدف تا پایان هفته','مانده هدف تا پایان ماه']
TRANS=str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩','01234567890123456789')
def clean(s):return str(s or '').replace('ي','ی').replace('ك','ک').replace('\ufeff','').strip()
def number(s):
 s=clean(s).translate(TRANS).replace(',','').replace('٬','').replace(' ','')
 if not s:return None
 try:return int(float(s))
 except:return None
def required(s,label):
 n=number(s)
 if n is None:raise ValueError(f'{label}: expected number, found {s!r}')
 return n
def optional(s):
 if clean(s) in ('','عدم تخصیص','-','—'):return None
 return number(s)
def transform(csvtext):
 rows=list(csv.reader(io.StringIO(csvtext.lstrip('\ufeff'))))
 if not rows:raise ValueError('Empty CSV')
 header=[clean(x) for x in rows[0]]
 if header[:len(EXPECTED)]!=EXPECTED:raise ValueError(f'Header mismatch: {header!r}')
 result=[]
 for line,r in enumerate(rows[1:],2):
  r=list(r)+['']*max(0,15-len(r));name=clean(r[0]);target=number(r[2])
  if not name or target is None or target<=0:continue # Skip total row
  d={'name':name,'exec':clean(r[1]) or 'تعیین نشده','target':target,
     'hq':required(r[3],f'row {line} HQ'),'fr':required(r[4],f'row {line} franchise'),
     'contracts':required(r[5],f'row {line} contracts'),
     'remaining':required(r[6],f'row {line} remaining'),
     'completing':optional(r[9]) or 0,
     'weeklyCommit':optional(r[11]),'monthlyCommit':optional(r[12]),
     'weeklyPlannedRemaining':optional(r[13]),'monthlyPlannedRemaining':optional(r[14])}
  if d['contracts']!=d['hq']+d['fr']:raise ValueError(f'Row {line}: contract sum mismatch')
  if d['remaining']!=d['target']-d['contracts']:raise ValueError(f'Row {line}: remaining mismatch')
  # A new commitment may be entered before its planned remaining value.
  # Keep both fields as they are; the dashboard shows the commitment immediately
  # and marks the progress unknown until a common meeting baseline is available.
  for p in ('weekly','monthly'):
   if d[p+'Commit'] is not None and d[p+'PlannedRemaining'] is None:
    print(f'NOTICE row {line}: {p} commitment exists; planned remainder not yet supplied')
  result.append(d)
 if not 20<=len(result)<=40:raise ValueError(f'Unexpected number of regions: {len(result)}')
 if sum(x['contracts'] for x in result)<50:raise ValueError('Suspicious contract totals')
 return result

def atomically_write(path,obj):
 tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');tmp.replace(path)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--csv',help='Read local CSV for verification or initial setup');args=ap.parse_args()
 if args.csv:csvtext=pathlib.Path(args.csv).read_text(encoding='utf-8-sig')
 else:
  req=urllib.request.Request(URL,headers={'User-Agent':'Mozilla/5.0 (DailyMarket-Dashboard/2.0)','Cache-Control':'no-cache'})
  with urllib.request.urlopen(req,timeout=35) as resp:csvtext=resp.read().decode('utf-8-sig')
 data=transform(csvtext);now=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
 signature=hashlib.sha256(json.dumps(data,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
 path=ROOT/'data.json';before={}
 if path.exists():
  try:before=json.loads(path.read_text(encoding='utf-8'))
  except Exception:pass
 payload={'success':True,'source':'Google Sheets published CSV' if not args.csv else 'CSV initial snapshot',
          'updatedAt':now,'signature':signature,'data':data}
 # Important: keep previous source fetch timestamp separately from business data change timestamp.
 payload['changedAt']=now if before.get('signature')!=signature else before.get('changedAt',now)
 atomically_write(path,payload)
 historypath=ROOT/'history.json';history=[]
 if historypath.exists():
  try:history=json.loads(historypath.read_text(encoding='utf-8')).get('snapshots',[])
  except Exception:pass
 if not history or history[-1].get('signature')!=signature:
  history.append({'capturedAt':now,'signature':signature,'regions':data})
  history=history[-180:]
  atomically_write(historypath,{'snapshots':history})
 print('OK',len(data),'regions',sum(x['contracts'] for x in data),'contracts','change=',before.get('signature')!=signature)
if __name__=='__main__':main()
