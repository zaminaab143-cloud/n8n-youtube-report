from scripts.mine_outliers import score_outliers,research

def test_outlier_score_relative_to_sample():
    rows=[{'view_count':100,'published_at':'2026-12-01T00:00:00Z'},{'view_count':10000,'published_at':'2026-12-02T00:00:00Z'}]
    result=score_outliers(rows)
    assert result[0]['view_count']==10000
    assert result[0]['relative_outlier_ratio']>1
    assert 'sample' in result[0]['score_scope']
    assert result[0]['views_per_day_estimate']>0

def test_research_with_mock_fetcher():
    p={'niche':'Test','outlier_search_queries':['a','b']}
    result=research(p,'fake-key',fetcher=lambda q,k:[{'view_count':10,'published_at':'2026-12-01T00:00:00Z','title':q}])
    assert result['status']=='ok' and len(result['topics'])==2
