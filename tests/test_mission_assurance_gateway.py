from mission_assurance_gateway import Decision,MissionAssuranceGateway,MissionAssuranceGatewayRequest
NOW=1000.0
DG="a"*64

def req(**changes):
    payload={"action":"dispatch","idempotency_key":"job-001","evidence":[{"id":"weather","source":"https://example.test/weather","digest":DG,"observed_at":990,"public":True}],"policy":{"allowed_actions":["dispatch"],"required_evidence_ids":["weather"],"max_evidence_age_s":60,"metric_bounds":{"drift":{"max":.2},"health":{"min":.9}}},"metrics":{"drift":.1,"health":.98}}
    payload.update(changes);return MissionAssuranceGatewayRequest(subject_id="mission",payload=payload,budget=8)

def test_valid_evidence_policy_metrics_and_idempotency_allow():
    r=MissionAssuranceGateway(clock=lambda:NOW).evaluate(req());assert r.decision is Decision.ALLOW;assert r.result["execute"] is True;assert len(r.result["reservation_token"])==64

def test_action_policy_refuses():
    r=MissionAssuranceGateway(clock=lambda:NOW).evaluate(req(action="delete"));assert "action_not_allowed" in r.reasons

def test_missing_required_evidence_refuses():
    p=req().payload;p["policy"]=dict(p["policy"],required_evidence_ids=["weather","telemetry"]);r=MissionAssuranceGateway(clock=lambda:NOW).evaluate(MissionAssuranceGatewayRequest("x",p,8));assert any(x.startswith("required_evidence_missing:") for x in r.reasons)

def test_stale_evidence_refuses():
    r=MissionAssuranceGateway(clock=lambda:NOW).evaluate(req(evidence=[{"id":"weather","source":"u","digest":DG,"observed_at":800,"public":True}]));assert "evidence_stale:weather" in r.reasons

def test_non_public_evidence_refuses():
    r=MissionAssuranceGateway(clock=lambda:NOW).evaluate(req(evidence=[{"id":"weather","source":"u","digest":DG,"observed_at":990,"public":False}]));assert "evidence_not_public:weather" in r.reasons

def test_metric_circuit_breaker_reports_exact_violation():
    r=MissionAssuranceGateway(clock=lambda:NOW).evaluate(req(metrics={"drift":.4,"health":.98}));assert r.decision is Decision.REFUSE;assert r.result["metric_violations"][0]=={"metric":"drift","observed":.4,"operator":"<=","limit":.2}

def test_duplicate_idempotency_refuses_side_effect():
    r=MissionAssuranceGateway(used_idempotency_keys=["job-001"],clock=lambda:NOW).evaluate(req());assert "duplicate_idempotency_key" in r.reasons;assert r.result["execute"] is False

def test_evidence_change_changes_reservation():
    gate=MissionAssuranceGateway(clock=lambda:NOW);a=gate.evaluate(req());b=gate.evaluate(req(evidence=[{"id":"weather","source":"u","digest":"b"*64,"observed_at":990,"public":True}]));assert a.result["reservation_token"]!=b.result["reservation_token"]
