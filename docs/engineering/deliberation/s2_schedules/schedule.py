"""Generate design schedules only. Usage: python schedule.py path/to/qwen_skills_s2_experiment_config.json"""
import sys, random, csv, json, collections, itertools, hashlib
from pathlib import Path
root=Path(__file__).resolve().parent
raw=Path(sys.argv[1]).read_bytes()
cfg=json.loads(raw)
print('Input sha256',hashlib.sha256(raw).hexdigest())
d=cfg['counterbalancing_design']
tasks=[t['task_id'] for t in cfg['unfamiliar_coding_tasks']]
models=[m['model_id'] for m in cfg['frozen_models']]
seeds=cfg['frozen_sampling_and_budgets']['repetition_seeds']
for extra in (False,True):
    arms=[a['condition_id'] for a in cfg['conditions']]+(['D0','D1'] if extra else [])
    n=len(arms)
    square=d['williams_6x6_square']
    if extra:
        offsets=[0,1,7,2,6,3,5,4]
        square=[[arms[(i+j)%n] for j in offsets] for i in range(n)]
    assert all(set(r)==set(arms) for r in square)
    assert all(set(c)==set(arms) for c in zip(*square))
    assert len(set(p for r in square for p in itertools.pairwise(r)))==n*(n-1)
    rng=random.Random(d['prng_master_seed'])
    rows=[]
    for repetition,seed in enumerate(seeds):
        order=tasks.copy()
        rng.shuffle(order)
        for k,m in enumerate(models if repetition%2==0 else models[::-1]):
            block=2*repetition+k+1
            for j,t in enumerate(order):
                ix=(repetition*len(tasks)+j+models.index(m)*(n//2))%n
                for pos,a in enumerate(square[ix],1):
                    rows.append((len(rows)+1,block,m,seed,t,pos,a))
    assert len(rows)==len(set((m,s,t,a) for _,_,m,s,t,_,a in rows))==n*60
    counts=collections.Counter((m,pos,a) for _,_,m,_,_,pos,a in rows)
    assert max(counts.values())-min(counts.values())<=1
    with open(root/f'order_{len(rows)}.csv','w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['trial','model_block','model','seed','task','position','condition'])
        w.writerows(rows)
    print(len(rows),'unique rows. Per model/condition/position range:',min(counts.values()),max(counts.values()))
