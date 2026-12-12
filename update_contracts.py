#!/usr/bin/env python3
"""Sync published Google Sheets contract-detail tab to contracts.json. No OAuth, no paid services.
CONFIGURATION: publish only the contracts tab to web as CSV, then add public URL to
contracts_source.json (csvUrl field) or GitHub Actions variable CONTRACTS_CSV_URL.
Fail closed: unavailable, private, or malformed sources never overwrite good snapshots.
"""
import argparse,csv,io,json,hashlib,os,pathlib,re,urllib.request,datetime,unicodedata
ROOT=pathlib.Path(__file__).resolve().parent
TRANS=str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩','01234567890123456789')
def clean(x):return unicodedata.normalize('NFKC',str(x or '')).replace('ي','ی').replace('ك','ک').replace('\ufeff','').strip()
def key(x):return re.sub(r'[\s\u200c\u200d\u200e\u200f.,،؛_\-–—\u0640]','',clean(x)).casefold()
def parse(text):
 rows=list(csv.reader(io.StringIO(text.lstrip('\ufeff')))); h=next((i for i,row in enumerate(rows) if len(row)>2 and key(row[0])==key('مدیر منطقه') and key(row[2])==key('قرارداد')),None)
 if h is None:raise ValueError('Missing expected columns: مدیر منطقه, ماه قرارداد, قرارداد')
 records=[];seen=set()
 for r in rows[h+1:]:
  r=r+['']*max(0,3-len(r));manager=clean(r[0]);month=clean(r[1]).translate(TRANS);contract=clean(r[2]);month=re.sub(r'[^0-9]','',month)
  if not manager or not contract or key(manager)==key('جمع کل'):continue
  if not re.fullmatch(r'14\d{4}',month):raise ValueError(f'Bad month for {manager}: {r[1]!r}')
  identity=(key(manager),month,key(contract))
  if identity in seen:continue
  seen.add(identity);records.append({'manager':manager,'month':month,'contract':contract})
 if not records:raise ValueError('No valid contract rows; refusing to overwrite the previous snapshot')
 return records

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--csv',help='Use local file for offline validation/test');a=ap.parse_args()
 cfg=json.loads((ROOT/'contracts_source.json').read_text(encoding='utf-8')) if (ROOT/'contracts_source.json').exists() else {}
 url=os.getenv('CONTRACTS_CSV_URL','').strip() or cfg.get('csvUrl','').strip()
 if a.csv:content=pathlib.Path(a.csv).read_text(encoding='utf-8-sig')
 else:
  if not url:raise SystemExit('CONTRACTS_CSV_URL is not configured. Publish only the contracts tab and put its CSV URL in contracts_source.json.')
  if not url.startswith('https://docs.google.com/spreadsheets/'):
   raise SystemExit('For safety, expected an HTTPS docs.google.com/spreadsheets CSV URL.')
  req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (DailyMarketContractSync/1.0)','Cache-Control':'no-cache'})
  with urllib.request.urlopen(req,timeout=30) as resp:
   content=resp.read(5_000_001).decode('utf-8-sig')
   if len(content)>5_000_000:raise ValueError('CSV too large')
 records=parse(content)
 now=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
 signature=hashlib.sha256(json.dumps(records,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
 path=ROOT/'contracts.json';old={}
 if path.exists():
  try:old=json.loads(path.read_text(encoding='utf-8'))
  except (ValueError,OSError):pass
 output={'success':True,'source':'Google Sheets contracts tab CSV' if not a.csv else 'Offline test CSV','updatedAt':now,'changedAt':now if old.get('signature')!=signature else old.get('changedAt') or now,'signature':signature,'records':records}
 tmp=path.with_suffix('.json.tmp');tmp.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');tmp.replace(path)
 print('OK:',len(records),'unique named contracts; months=',','.join(sorted(set(x['month'] for x in records))))
if __name__=='__main__':main()
