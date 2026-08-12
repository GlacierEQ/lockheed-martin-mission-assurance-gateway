#!/usr/bin/env python3
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"src"))
from mission_assurance_gateway import Decision,MissionAssuranceGateway,MissionAssuranceGatewayRequest

def main():
    q=MissionAssuranceGatewayRequest("operate",{"action":"dispatch","idempotency_key":"mission-42","evidence":[{"id":"public-weather","source":"https://example.test/weather","digest":"a"*64,"observed_at":995,"public":True},{"id":"public-health","source":"https://example.test/health","digest":"b"*64,"observed_at":997,"public":True}],"policy":{"allowed_actions":["dispatch"],"required_evidence_ids":["public-weather","public-health"],"max_evidence_age_s":30,"metric_bounds":{"drift":{"max":.15},"health":{"min":.95}}},"metrics":{"drift":.04,"health":.99}},8,not_after=1100)
    r=MissionAssuranceGateway(clock=lambda:1000).evaluate(q);print(json.dumps(r.as_dict(),indent=2,sort_keys=True))
    if r.decision is not Decision.ALLOW:return 2
    if r.result["execute"] is not True:return 3
    if len(r.result["reservation_token"])!=64:return 4
    if not MissionAssuranceGateway.verify_receipt(r):return 5
    return 0
if __name__=="__main__":raise SystemExit(main())
