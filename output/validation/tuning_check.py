from pathlib import Path
import csv
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from grade import SCENARIOS
from rdtsim import Workload, WORKLOADS
from rdtsim.cli import run_once
out=Path('output/validation/tuning');out.mkdir(exist_ok=True)
rows=[]
for protocol in ('gbn','sr'):
 for window in (2,4,8,16,32):
  for timeout in (5,10,15,20,21,25,30,40):
   overheads=[];lates=[];correct=True
   for name,channel in SCENARIOS:
    common=dict(protocol='student.'+protocol,channel=channel,settings=['N='+str(window),'TIMEOUT='+str(timeout)])
    runs=[run_once(workload=Workload('custom'),seed=seed,**common) for seed in range(5)]
    game=[run_once(workload=WORKLOADS['gaming'],seed=seed,**common) for seed in range(3)]
    overhead=sum(r.overhead for r in runs)/5
    late=sum(r.late_fraction for r in game)/3
    ok=all(r.ok for r in runs+game);correct &= ok
    rows.append(dict(protocol=protocol,window=window,timeout=timeout,scenario=name,correct=ok,overhead=overhead,late_percent=100*late))
    overheads.append(overhead);lates.append(late)
   if max(overheads)<=3 and max(lates)<=.05 and correct:print('ALL PASS',protocol,window,timeout,flush=True)
  print('Completed',protocol,'N='+str(window),flush=True)
with (out/'parameter_sweep.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
for protocol in ('gbn','sr'):
 grouped=[]
 for n in (2,4,8,16,32):
  for t in (5,10,15,20,21,25,30,40):
   group=[r for r in rows if r['protocol']==protocol and r['window']==n and r['timeout']==t]
   grouped.append((max(r['overhead'] for r in group),max(r['late_percent'] for r in group),n,t))
 print(protocol,'Best deadline:',min(grouped,key=lambda v:v[1]))
 eligible=[v for v in grouped if v[0]<=3]
 print(protocol,'Best deadline with overhead<=3:',min(eligible,key=lambda v:v[1]) if eligible else 'No candidate meets overhead budget')
 print(protocol,'Best overhead:',min(grouped))
