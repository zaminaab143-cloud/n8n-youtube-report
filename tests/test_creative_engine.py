import json
from scripts.common import load_profile
from scripts.hook_generator import generate_hooks, score_hook
from scripts.pacing_engine import build_pacing_map
from scripts.fact_ledger import build_fact_ledger
from scripts.script_generator import generate_story


def test_profile_validation():
    p=load_profile()
    assert p['niche']=='Roblox Stories' and p['target_wpm']==165
    assert p['max_flat_zone_seconds'] == 3

def test_hooks_five_scored():
    hooks=generate_hooks('the abandoned server',['open_loop','unexpected_rule'])
    assert len(hooks)==5
    assert all(0<=h['score']<=1 and h['text'] for h in hooks)
    assert score_hook('Why did the server disappear?')['curiosity']>0

def test_story_local_is_original_and_paced():
    p=load_profile(); result=generate_story('the missing avatar',p,use_llm=False)
    assert result['fictional'] and result['generator']=='local_fallback'
    assert len(result['hook_options'])==5
    assert 30 <= result['estimated_duration_seconds'] <= 60
    assert result['pacing_map'] and all(x['duration']<=p['visual_cut_interval_seconds']+0.5 for x in result['pacing_map'])
    assert result['fact_ledger']['disclosure_recommended']

def test_fact_ledger_flags_unsourced_claim():
    ledger=build_fact_ledger('This is the only official way to get 100 coins.',fictional=False)
    assert any(c['review_required'] for c in ledger['entries'])
