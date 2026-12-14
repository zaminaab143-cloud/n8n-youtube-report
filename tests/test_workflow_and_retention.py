import json
from pathlib import Path
import subprocess
import pytest
from scripts.retention_diff import align_retention,recommendations,save_reviewed_rules

def test_retention_alignment_uses_input_data_only(tmp_path):
    transcript={'duration':10,'segments':[{'start':0,'end':5,'text':'opening scene'},{'start':5,'end':10,'text':'ending twist'}]}
    aligned=align_retention([{'time_seconds':2,'retention':0.8},{'time_seconds':7,'retention':0.3}],transcript)
    assert aligned[0]['transcript_excerpt']=='opening scene'
    assert aligned[1]['possible_drop'] is True
    rec=recommendations(aligned); assert rec and 'Hypothesis only' in rec[0]
    file=tmp_path/'rules.md'
    assert not save_reviewed_rules(rec,str(file),approved=False) and not file.exists()
    assert save_reviewed_rules(rec,str(file),approved=True) and file.exists()

def test_n8n_json_valid_and_has_approval_gates():
    workflow=json.loads(Path('n8n/studio_master_workflow.json').read_text())
    names={n['name'] for n in workflow['nodes']}
    assert 'Stage 1 — Weekly intelligence schedule' in names
    assert 'Stage 2 — Human insight approval gate' in names
    assert 'Stage 3 — Explicit publish approval request' in names
    assert 'Stage 4 — Wait 72 hours after publishing callback' in names
    assert workflow['active'] is False
    ids=[n['id'] for n in workflow['nodes']]
    assert len(ids)==len(set(ids))
    node_names={n['name'] for n in workflow['nodes']}
    for source, ports in workflow['connections'].items():
        assert source in node_names
        for edges in ports.get('main', []):
            assert all(edge['node'] in node_names for edge in edges)

def test_github_action_yaml_parse():
    yaml=pytest.importorskip('yaml')
    for path in Path('.github/workflows').glob('*.yml'):
        parsed=yaml.load(path.read_text(),Loader=yaml.BaseLoader)
        assert isinstance(parsed,dict) and 'jobs' in parsed and 'on' in parsed
        assert 'workflow_dispatch' in parsed['on']
        for job in parsed['jobs'].values():
            for step in job.get('steps', []):
                if 'run' in step:
                    check=subprocess.run(['bash','-n'],input=step['run'],text=True,capture_output=True)
                    assert check.returncode==0, f"{path}: {check.stderr}"
