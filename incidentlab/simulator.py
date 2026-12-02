"""A structural simulation. Ground truth never enters the observation returned to ML."""
from dataclasses import dataclass
import numpy as np

SERVICES = ['gateway', 'checkout', 'inventory', 'payment', 'database']
DEPENDENCIES = {'gateway': ['checkout'], 'checkout': ['inventory', 'payment'],
                'inventory': ['database'], 'payment': ['database'], 'database': []}
METRICS = ['latency_ms', 'error_rate', 'cpu_pct', 'memory_pct', 'pool_pct']
BASE = np.array([[45,.002,22,35,12],[35,.002,28,40,20],[20,.001,25,38,24],
                 [25,.002,20,32,18],[12,.001,30,45,30]], dtype=float)
FAULTS = {
 'slow_query': {'label': 'Slow database queries', 'roots': ['database'], 'action': 'clear_query'},
 'pool_exhaustion': {'label': 'Connection pool exhaustion', 'roots': ['inventory','payment','database'], 'action': 'reset_pool'},
 'memory_leak': {'label': 'Memory leak', 'roots': ['checkout','inventory','payment'], 'action': 'restart'},
 'downstream_timeout': {'label': 'Downstream timeout', 'roots': ['inventory','payment'], 'action': 'restore_dependency'},
 'bad_deploy': {'label': 'Broken deployment', 'roots': ['checkout','inventory','payment'], 'action': 'rollback'},
 'healthy_spike': {'label': 'Healthy traffic spike', 'roots': [], 'action': None},
 'healthy': {'label': 'Healthy baseline', 'roots': [], 'action': None},
}
ACTIONS = {'clear_query', 'reset_pool', 'restart', 'restore_dependency', 'rollback'}

@dataclass
class Episode:
    observation: dict
    truth: dict


def ancestors(service):
    result = set()
    frontier = [service]
    while frontier:
        child = frontier.pop()
        for parent, children in DEPENDENCIES.items():
            if child in children and parent not in result:
                result.add(parent)
                frontier.append(parent)
    return result


def simulate(seed=42, fault='pool_exhaustion', root=None, severity=1.0, recovered=False,
             windows=36, onset=12):
    if fault not in FAULTS:
        raise ValueError('Unknown scenario')
    if not 0.2 <= severity <= 3:
        raise ValueError('Severity must be between 0.2 and 3')
    rng = np.random.default_rng(seed)
    candidates = FAULTS[fault]['roots']
    if candidates:
        root = root or str(rng.choice(candidates))
        if root not in candidates:
            raise ValueError('Invalid root for this scenario')
    else:
        root = None
    active = root is not None and not recovered
    workload = float(rng.uniform(.8,1.3))
    telemetry = []
    # Deployment and log observations are available at incident time, not labels.
    deployments = []
    if rng.random() < .35:
        deployments.append({'service': str(rng.choice(SERVICES)), 'window': onset-3, 'version': f'v{seed % 97 + 1}'})
    if fault == 'bad_deploy' and active:
        deployments.append({'service': root, 'window': onset-1, 'version': f'v{seed % 97 + 2}'})
    logs = []
    phrases = {
        'slow_query': 'statement duration exceeded query budget',
        'pool_exhaustion': 'connection acquisition wait exceeded budget',
        'memory_leak': 'garbage collection pause; allocation pressure elevated',
        'downstream_timeout': 'upstream request deadline exceeded',
        'bad_deploy': 'configuration validation error in deployed version',
    }
    for t in range(windows):
        values = BASE.copy()
        values[:,0] *= workload
        values[:,2] *= workload
        values += rng.normal(size=values.shape) * np.array([3,.001,3,2,3])
        if fault == 'healthy_spike' and t >= onset:
            values[:,0] += 8 * severity
            values[:,2] += 17 * severity
        if active and t >= onset:
            i = SERVICES.index(root)
            s = severity * float(rng.uniform(.85,1.15))
            if fault == 'slow_query':
                values[i] += [150*s,.015*s,48*s,4*s,15*s]
            elif fault == 'pool_exhaustion':
                values[i] += [110*s,.08*s,6*s,5*s,65*s]
            elif fault == 'memory_leak':
                growth = min(1., (t-onset+1)/12)
                values[i] += [100*s*growth,.035*s*growth,20*s,55*s*growth,3*s]
            elif fault == 'downstream_timeout':
                values[i] += [180*s,.13*s,2*s,2*s,8*s]
            elif fault == 'bad_deploy':
                values[i] += [60*s,.22*s,8*s,3*s,5*s]
            for parent in ancestors(root):
                j = SERVICES.index(parent)
                values[j,0] += 110*s * float(rng.uniform(.7,1.3))
                values[j,1] += .035*s
                values[j,2] += 5*s
            if t in (onset+1, onset+6, windows-1):
                logs.append({'service': root, 'window': t, 'message': phrases[fault]})
                for parent in sorted(ancestors(root)):
                    logs.append({'service': parent, 'window': t, 'message': 'request dependency slow or unavailable'})
        values[:,0] = np.maximum(values[:,0],1)
        values[:,1] = np.clip(values[:,1],0,1)
        values[:,2:] = np.clip(values[:,2:],0,100)
        telemetry.append({'window': t, 'services': {
            name: {metric: round(float(values[i,k]),4) for k,metric in enumerate(METRICS)}
            for i,name in enumerate(SERVICES)}})
    # Use numeric telemetry evidence independent of ground-truth incident name.
    observation = {'services': SERVICES, 'dependencies': DEPENDENCIES, 'telemetry': telemetry,
                   'logs': logs, 'deployments': deployments, 'window_seconds': 10}
    return Episode(observation, {'fault': fault, 'root': root, 'onset': onset if active else None,
                                'active': active, 'seed': seed, 'severity': severity})


def intervene(episode, service, action):
    if service not in SERVICES or action not in ACTIONS:
        raise ValueError('Action or service outside allowlist')
    truth = episode.truth
    matched = (truth['active'] and service == truth['root'] and action == FAULTS[truth['fault']]['action'])
    # State-changing intervention in the simulator; never a host shell command.
    return simulate(truth['seed'], truth['fault'], truth['root'], truth['severity'],
                    recovered=bool(matched or not truth['active'])), bool(matched)
