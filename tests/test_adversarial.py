from mission_assurance_gateway import Decision,MissionAssuranceGateway,MissionAssuranceGatewayRequest
DG="c"*64
BASE={"action":"dispatch","idempotency_key":"k","evidence":[{"id":"e","source":"u","digest":DG,"observed_at":100,"public":True}],"policy":{"allowed_actions":["dispatch"],"required_evidence_ids":["e"],"max_evidence_age_s":100,"metric_bounds":{"health":{"min":.9}}},"metrics":{"health":.95}}
def make(update=None,**kw):p=dict(BASE);p.update(update or {});v=dict(subject_id="a",payload=p,budget=8);v.update(kw);return MissionAssuranceGatewayRequest(**v)
def test_nan_metric_refuses():r=MissionAssuranceGateway(clock=lambda:110).evaluate(make({"metrics":{"health":float('nan')}}));assert r.decision is Decision.REFUSE
def test_unknown_bypass_field_refuses():r=MissionAssuranceGateway(clock=lambda:110).evaluate(make({"skip_policy":True}));assert r.decision is Decision.REFUSE
def test_bad_evidence_digest_refuses():e=[dict(BASE["evidence"][0],digest="fake")];r=MissionAssuranceGateway(clock=lambda:110).evaluate(make({"evidence":e}));assert "evidence_0_digest_invalid" in r.reasons
def test_future_evidence_refuses():e=[dict(BASE["evidence"][0],observed_at=200)];r=MissionAssuranceGateway(clock=lambda:110).evaluate(make({"evidence":e}));assert "evidence_from_future:e" in r.reasons
def test_missing_required_metric_refuses():r=MissionAssuranceGateway(clock=lambda:110).evaluate(make({"metrics":{}}));assert "required_metric_missing:health" in r.reasons
def test_boolean_budget_refuses():r=MissionAssuranceGateway(clock=lambda:110).evaluate(make(budget=True));assert "budget_invalid" in r.reasons
def test_expired_request_refuses():r=MissionAssuranceGateway(clock=lambda:110).evaluate(make(not_after=109));assert "request_expired" in r.reasons
