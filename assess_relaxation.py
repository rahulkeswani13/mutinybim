from pathlib import Path
import numpy as np
from analyze_study import parse_probes,parse_solve_log
from study_config import CRITERIA as c
from check_case import check_case
root=Path(__file__).resolve().parent/'relaxation'
print('# Under-relaxation trial on the 90,000-cell baseline\n')
print('Both cases restart the original 150/150 CFM room at iteration 3000. Only the relaxation factors differ. Control uses p=0.3 and U, k, epsilon=0.7. Damped uses p=0.2 and U, k, epsilon=0.4. Assess iterations 3501–4000 against the original criteria. Compare probe means with 3001–3500. The case_meta.json files describe the source checkpoint.\n')
for name in ['control','damped']:
 d=root/name
 l=parse_solve_log(d/'solve.log')
 p=parse_probes(d/'postProcessing/occupiedProbes/3000/U')
 assert l['completed'] and l['iters']==list(range(3001,4001)) and np.array_equal(p['times'][-1000:],l['iters'])
 q=check_case(d,False)
 assert q['final']['step']==4000
 print('##',name.title(),'\n')
 for row in q['rows'][1:]:
  print(f"Iteration {row['step']} — corridor {row['flows_cfm']['corridor']:.5f} CFM, net outward {row['net_cfm']:.5f} CFM. Flux check passed = {row['pass']}.\n")
 mx={k:max(v[-500:]) for k,v in l['init_res'].items()}
 print('Peak initial residuals over the last 500 iterations ('+str(sum(v<=c['residual_max_strict'] for v in mx.values()))+'/6 pass)\n')
 print(', '.join(f'{k} {v:.5g}' for k,v in mx.items()))
 u=p['speed'][-500:]
 m=u.mean(0)
 ok=np.ones(8,dtype=bool)
 print('\n| Probe | Speed range | Std dev | Mean drift | Pass |\n|---|---:|---:|---:|---|')
 a=[np.ptp(u,axis=0),u.std(0),abs(m-p['speed'][-1000:-500].mean(0))]
 for key,v in zip(['range','std','drift'],a):
  ok &= v<=np.maximum(c['probe_'+key+'_abs'],m*c['probe_'+key+'_rel'])
 for i in range(8):print(f'| P{i+1} |',*(f'{v[i]:.5f} |' for v in a),str(ok[i]),'|')
 print(f'\nAll speed values in m/s. {sum(ok)}/8 probes pass.\n')
