"""Incident-level held-out benchmark. No LLM quality claims from offline runs."""
import json
import time
from pathlib import Path
import numpy as np
from .simulator import FAULTS, simulate, intervene
from .ml import Models, rules_baseline
from .agent import Investigator


def run_benchmark(count=140, output='artifacts/benchmark.json', models=None):
    models=models or Models()
    investigator=Investigator(models)
    faults=list(FAULTS)
    totals={name:{'detected':0,'false_alerts':0,'top1':0,'top3':0} for name in ['rules','ml_without_graph','ml_with_graph']}
    positives=negatives=attempted=resolved=abstained=0
    delays=[]; durations=[]; rows=[]
    for i in range(count):
        # Disjoint episode seeds; alternating held-out severity regimes.
        severity=float(np.random.default_rng(910000+i).uniform(.35,.65) if i%2 else np.random.default_rng(910000+i).uniform(1.6,2.0))
        e=simulate(900000+i,faults[i%len(faults)],severity=severity)
        positive=e.truth['active']
        positives+=int(positive); negatives+=int(not positive)
        started=time.perf_counter()
        full=investigator.run(e.observation)
        durations.append((time.perf_counter()-started)*1000)
        no_graph=models.investigate(e.observation,use_graph=False)
        rules=rules_baseline(e.observation)
        predictions={'rules':rules,'ml_without_graph':no_graph,'ml_with_graph':full['analysis']}
        for name,p in predictions.items():
            ranking=p['ranking'] if name=='rules' else [r['service'] for r in p['ranking']]
            totals[name]['detected']+=int(positive and p['detected'])
            totals[name]['false_alerts']+=int(not positive and p['detected'])
            totals[name]['top1']+=int(positive and ranking[0]==e.truth['root'])
            totals[name]['top3']+=int(positive and e.truth['root'] in ranking[:3])
        if positive:
            first=full['analysis']['first_detection_window']
            if first is not None and first>=e.truth['onset']:
                delays.append((first-e.truth['onset'])*10)
            abstained+=int(full['plan'] is None)
        success=False
        if full['plan']:
            attempted+=1
            after,success=intervene(e,full['plan']['service'],full['plan']['action'])
            # Check observed post-intervention health as well as simulator truth.
            success=success and not models.investigate(after.observation)['detected']
            resolved+=int(success)
        rows.append({'episode_seed':e.truth['seed'],'fault':e.truth['fault'],'root':e.truth['root'],
                     'severity':severity,'detected':full['analysis']['detected'],
                     'predicted_root':full['analysis']['ranking'][0]['service'],
                     'plan':full['plan'],'recovered':bool(success)})
    metrics={}
    for name,t in totals.items():
        metrics[name]={'detection_recall':t['detected']/max(positives,1),
                       'false_alert_episode_rate':t['false_alerts']/max(negatives,1),
                       'root_top1_accuracy':t['top1']/max(positives,1),
                       'root_top3_accuracy':t['top3']/max(positives,1), 'counts':t}
    result={'benchmark_version':1,'environment':'synthetic structural simulator, single fault per episode',
            'seed_range':[900000,900000+count-1], 'episodes':count,'fault_episodes':positives,'healthy_episodes':negatives,
            'metrics':metrics, 'recovery':{'attempted':attempted,'verified_successes':resolved,
                'success_rate_when_attempted':resolved/max(attempted,1),'fault_episode_abstention_rate':abstained/max(positives,1)},
            'latency':{'offline_investigation_p50_ms':float(np.percentile(durations,50)),
                       'offline_investigation_p95_ms':float(np.percentile(durations,95)),
                       'median_detect_delay_seconds_for_detected_after_onset':float(np.median(delays)) if delays else None},
            'training':models.training,
            'limitations':['No real incidents, concurrent faults, network services, or real recovery measured.',
              'Held-out seeds and shifted severity, but shared simulator mechanisms; this is not out-of-domain validation.',
              'No live LLM was used. No semantic factuality, LLM latency, token cost, or LLM-only baseline has been measured.',
              'Root ranking scores are uncalibrated. Top-k accuracy includes all faulty episodes, even missed detections.',
              'False alerts are measured per episode, not per service-day. Recovery is counterfactual simulation.',
              'Offline latency excludes model training and does not represent production throughput.'], 'episodes_detail':rows}
    target=Path(output); target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(result,indent=2))
    return result
