"""Pre-side-effect mission assurance over evidence, policy, metrics, and idempotency."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence


def _json_safe(obj: object) -> object:
    if isinstance(obj, float) and not math.isfinite(obj):
        return {"__nonfinite_float__": repr(obj)}
    if isinstance(obj, Mapping):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, (set, frozenset)):
        return sorted((_json_safe(v) for v in obj), key=str)
    return obj


def _digest(obj: object) -> str:
    payload=json.dumps(_json_safe(obj),sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False,default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


class Decision(str,Enum):
    ALLOW="ALLOW"
    REFUSE="REFUSE"


@dataclass(frozen=True)
class MissionAssuranceGatewayRequest:
    subject_id:str
    payload:dict[str,Any]=field(default_factory=dict)
    budget:float=8.0
    grant_id:str|None=None
    not_after:float|None=None


@dataclass(frozen=True)
class MissionAssuranceGatewayReceipt:
    decision:Decision
    reasons:tuple[str,...]
    digest:str
    metrics:dict[str,Any]=field(default_factory=dict)
    result:dict[str,Any]=field(default_factory=dict)
    def as_dict(self)->dict[str,Any]:
        return {"decision":self.decision.value,"reasons":list(self.reasons),"digest":self.digest,"metrics":self.metrics,"result":self.result}


class MissionAssuranceGateway:
    """Fail closed unless evidence, policy, finite metrics, and idempotency all hold."""
    VALID_PAYLOAD_KEYS=frozenset({"action","evidence","policy","metrics","idempotency_key"})
    VALID_EVIDENCE_KEYS=frozenset({"id","source","digest","observed_at","public"})
    VALID_POLICY_KEYS=frozenset({"allowed_actions","required_evidence_ids","max_evidence_age_s","metric_bounds"})
    VALID_BOUND_KEYS=frozenset({"min","max"})
    MAX_EVIDENCE=128
    MAX_METRICS=128
    BASE_WORK_UNITS=1.0
    ITEM_WORK_UNITS=.05

    def __init__(self, *, used_idempotency_keys:Sequence[str]|None=None, clock:Callable[[],float]|None=None)->None:
        self._used=frozenset(used_idempotency_keys or ())
        self._clock=clock or time.time

    @staticmethod
    def _nonempty(v:Any,name:str)->str:
        if not isinstance(v,str) or not v.strip(): raise ValueError(f"{name}_missing")
        return v.strip()

    @staticmethod
    def _finite(v:Any,name:str)->float:
        if not isinstance(v,(int,float)) or isinstance(v,bool) or not math.isfinite(float(v)): raise ValueError(f"{name}_non_finite")
        return float(v)

    def _refuse(self,req:MissionAssuranceGatewayRequest,reasons:list[str],result:dict[str,Any]|None=None)->MissionAssuranceGatewayReceipt:
        unique=tuple(sorted(set(reasons)));result=result or {}
        body={"subject_id":req.subject_id,"payload":req.payload,"budget":req.budget,"not_after":req.not_after,"decision":"REFUSE","reasons":unique,"result":result}
        return MissionAssuranceGatewayReceipt(Decision.REFUSE,unique,_digest(body),{"bounded":True,"reason_count":len(unique)},result)

    def evaluate(self,req:MissionAssuranceGatewayRequest)->MissionAssuranceGatewayReceipt:
        if not isinstance(req,MissionAssuranceGatewayRequest):raise TypeError("req must be MissionAssuranceGatewayRequest")
        reasons=[]
        if not req.subject_id or not req.subject_id.strip():reasons.append("subject_id_missing")
        if not isinstance(req.budget,(int,float)) or isinstance(req.budget,bool) or not math.isfinite(float(req.budget)):reasons.append("budget_invalid")
        elif req.budget<=0:reasons.append("budget_non_positive")
        if req.not_after is not None:
            if not isinstance(req.not_after,(int,float)) or isinstance(req.not_after,bool) or not math.isfinite(float(req.not_after)):reasons.append("request_expiry_invalid")
            elif self._clock()>float(req.not_after):reasons.append("request_expired")
        unknown=set(req.payload)-self.VALID_PAYLOAD_KEYS
        if unknown:reasons.append("payload_keys_unknown:"+",".join(sorted(unknown)))
        if reasons:return self._refuse(req,reasons)
        try:
            action=self._nonempty(req.payload.get("action"),"action")
            idem=self._nonempty(req.payload.get("idempotency_key"),"idempotency_key")
        except ValueError as exc:return self._refuse(req,[str(exc)])
        if len(idem)>128:return self._refuse(req,["idempotency_key_too_long"])
        if idem in self._used:return self._refuse(req,["duplicate_idempotency_key"],{"idempotency_key":idem,"execute":False})

        policy=req.payload.get("policy")
        evidence=req.payload.get("evidence")
        observed_metrics=req.payload.get("metrics")
        if not isinstance(policy,Mapping):return self._refuse(req,["policy_missing"])
        if set(policy)-self.VALID_POLICY_KEYS:return self._refuse(req,["policy_keys_unknown:"+",".join(sorted(set(policy)-self.VALID_POLICY_KEYS))])
        if not isinstance(evidence,list) or not evidence:return self._refuse(req,["evidence_missing"])
        if len(evidence)>self.MAX_EVIDENCE:return self._refuse(req,["evidence_over_limit"])
        if not isinstance(observed_metrics,Mapping):return self._refuse(req,["metrics_missing"])
        if len(observed_metrics)>self.MAX_METRICS:return self._refuse(req,["metrics_over_limit"])

        allowed=policy.get("allowed_actions")
        required=policy.get("required_evidence_ids")
        bounds=policy.get("metric_bounds")
        max_age=policy.get("max_evidence_age_s")
        if not isinstance(allowed,list) or not all(isinstance(x,str) and x for x in allowed):return self._refuse(req,["allowed_actions_invalid"])
        if action not in allowed:return self._refuse(req,["action_not_allowed"])
        if not isinstance(required,list) or not all(isinstance(x,str) and x for x in required):return self._refuse(req,["required_evidence_ids_invalid"])
        try:max_age=self._finite(max_age,"max_evidence_age_s")
        except ValueError as exc:return self._refuse(req,[str(exc)])
        if max_age<0:return self._refuse(req,["max_evidence_age_s_out_of_range"])
        if not isinstance(bounds,Mapping):return self._refuse(req,["metric_bounds_invalid"])

        now=self._clock(); normalized=[];evidence_ids=set(); evidence_errors=[]
        for i,item in enumerate(evidence):
            if not isinstance(item,Mapping):return self._refuse(req,[f"evidence_{i}_invalid"])
            extra=set(item)-self.VALID_EVIDENCE_KEYS
            if extra:return self._refuse(req,[f"evidence_{i}_keys_unknown:"+",".join(sorted(extra))])
            try:
                eid=self._nonempty(item.get("id"),f"evidence_{i}_id")
                source=self._nonempty(item.get("source"),f"evidence_{i}_source")
                observed=self._finite(item.get("observed_at"),f"evidence_{i}_observed_at")
            except ValueError as exc:return self._refuse(req,[str(exc)])
            dg=item.get("digest")
            if not isinstance(dg,str) or not re.fullmatch(r"[0-9a-fA-F]{64}",dg):return self._refuse(req,[f"evidence_{i}_digest_invalid"])
            if item.get("public") is not True:evidence_errors.append(f"evidence_not_public:{eid}")
            age=now-observed
            if age<0:evidence_errors.append(f"evidence_from_future:{eid}")
            elif age>max_age:evidence_errors.append(f"evidence_stale:{eid}")
            evidence_ids.add(eid)
            normalized.append({"id":eid,"source":source,"digest":dg.lower(),"observed_at":observed,"public":True})
        missing=sorted(set(required)-evidence_ids)
        if missing:evidence_errors.append("required_evidence_missing:"+",".join(missing))
        if evidence_errors:return self._refuse(req,evidence_errors,{"execute":False,"available_evidence_ids":sorted(evidence_ids)})

        metric_violations=[]; normalized_metrics={}
        for name,value in observed_metrics.items():
            if not isinstance(name,str) or not name:return self._refuse(req,["metric_name_invalid"])
            try:val=self._finite(value,f"metric_{name}")
            except ValueError as exc:return self._refuse(req,[str(exc)])
            normalized_metrics[name]=val
        for name,spec in bounds.items():
            if name not in normalized_metrics:return self._refuse(req,[f"required_metric_missing:{name}"])
            if not isinstance(spec,Mapping) or set(spec)-self.VALID_BOUND_KEYS:return self._refuse(req,[f"metric_bound_invalid:{name}"])
            if "min" not in spec and "max" not in spec:return self._refuse(req,[f"metric_bound_empty:{name}"])
            val=normalized_metrics[name]
            if "min" in spec:
                try:minimum=self._finite(spec["min"],f"metric_{name}_min")
                except ValueError as exc:return self._refuse(req,[str(exc)])
                if val<minimum:metric_violations.append({"metric":name,"observed":val,"operator":">=","limit":minimum})
            if "max" in spec:
                try:maximum=self._finite(spec["max"],f"metric_{name}_max")
                except ValueError as exc:return self._refuse(req,[str(exc)])
                if val>maximum:metric_violations.append({"metric":name,"observed":val,"operator":"<=","limit":maximum})
        if metric_violations:return self._refuse(req,["circuit_breaker_metric_violation"],{"execute":False,"metric_violations":metric_violations})

        work=self.BASE_WORK_UNITS+(len(evidence)+len(observed_metrics))*self.ITEM_WORK_UNITS
        if work>float(req.budget):return self._refuse(req,["work_budget_exceeded"],{"execute":False,"work_units":work,"budget_units":float(req.budget)})
        evidence_root=_digest(sorted(normalized,key=lambda x:x["id"]));policy_fp=_digest(policy);metrics_fp=_digest(normalized_metrics)
        reservation=_digest({"idempotency_key":idem,"action":action,"evidence_root":evidence_root,"policy":policy_fp,"metrics":metrics_fp})
        result={"execute":True,"action":action,"idempotency_key":idem,"reservation_token":reservation,"evidence_root":evidence_root,"policy_fingerprint":policy_fp,"metrics_fingerprint":metrics_fp}
        metrics={"bounded":True,"evidence_count":len(evidence),"metric_count":len(observed_metrics),"work_units":round(work,6),"budget_units":float(req.budget)}
        body={"subject_id":req.subject_id,"decision":"ALLOW","result":result,"metrics":metrics,"not_after":req.not_after}
        return MissionAssuranceGatewayReceipt(Decision.ALLOW,("mission_assurance_satisfied",),_digest(body),metrics,result)

    @staticmethod
    def verify_receipt(r:MissionAssuranceGatewayReceipt)->bool:
        return isinstance(r,MissionAssuranceGatewayReceipt) and r.metrics.get("bounded") is True and len(r.digest)==64 and r.decision in {Decision.ALLOW,Decision.REFUSE}

Mechanism=MissionAssuranceGateway


def cli(argv:Sequence[str]|None=None)->int:
    p=argparse.ArgumentParser(description="Evaluate pre-side-effect mission assurance request from JSON.");p.add_argument("--input","-i");a=p.parse_args(argv)
    try:
        raw=Path(a.input).read_text() if a.input else sys.stdin.read();d=json.loads(raw)
        if not isinstance(d,Mapping):raise ValueError("request JSON must be an object")
        gate=MissionAssuranceGateway(used_idempotency_keys=d.get("used_idempotency_keys") or [])
        q=MissionAssuranceGatewayRequest(subject_id=str(d.get("subject_id","")),payload=dict(d.get("payload") or {}),budget=d.get("budget",8),grant_id=d.get("grant_id"),not_after=d.get("not_after"));r=gate.evaluate(q)
    except Exception as exc:print(json.dumps({"decision":"REFUSE","reasons":[f"cli_input_error:{type(exc).__name__}:{exc}"]},sort_keys=True));return 2
    print(json.dumps(r.as_dict(),indent=2,sort_keys=True));return 0 if r.decision is Decision.ALLOW else 2
