"""交付争议后的包来源追查与缺证分片补做领域服务。

这里保存一个可直接演示的 V2 争议现场，并在内存中维护：
- 字幕包装包清单实际采用的录音/音轨；
- 采集回执、校验结论和证据适用包；
- 缺证分片补做单、领用回执和下一轮转写实际拿到的材料；
- 材料字节是否可取。

所有状态流转都集中在本服务，路由层只做 HTTP 适配。
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Any

from app.store import store

CST = timezone(timedelta(hours=8))
PROGRAM_START = "2026-09-01T09:00:00+08:00"
PROGRAM_END = "2026-09-01T11:00:00+08:00"
PROGRAM_START_DT = datetime(2026, 9, 1, 9, 0, tzinfo=CST)
SHARD_SECONDS = 300
TOTAL_SHARDS = 24

V2_PACK = "SBPK-0002"
V3_PACK = "SBPK-0003"
MEDIA_SOURCE = "MEDI-0001"


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def _shard_time(seq: int, offset_seconds: int = 5) -> str:
    return _iso(PROGRAM_START_DT + timedelta(seconds=(seq - 1) * SHARD_SECONDS + offset_seconds))


def _norm(value: Any) -> str:
    return str(value or "").strip()


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return _norm(value).casefold() in {"1", "true", "yes", "y", "是", "可取", "可用"}


class SourceTraceService:
    """包来源视图、证据适用性和重投领用状态机。"""

    def __init__(self) -> None:
        self.state: dict[str, Any] = self._seed_state()

    # ------------------------------------------------------------------
    # Seed / reset
    # ------------------------------------------------------------------
    def reset(self) -> dict[str, Any]:
        self.state = self._seed_state()
        return self.state

    def _seed_state(self) -> dict[str, Any]:
        shards: list[dict[str, Any]] = []
        tracks: list[dict[str, Any]] = []
        materials: dict[str, dict[str, Any]] = {}

        for seq in range(1, TOTAL_SHARDS + 1):
            shard_ref = f"MEDI-0001-S{seq:02d}"
            shard_code = f"SHRD-{seq:04d}"
            recording = f"REC-V2-S{seq:02d}-ORIG"
            credential = f"CRED-PACK-V2-S{seq:02d}"
            start = (seq - 1) * SHARD_SECONDS
            end = seq * SHARD_SECONDS

            if seq == 4:
                verification = "未取得校验"
                checksum = ""
                receipt_no = ""
                evidence_status = "缺校验"
            elif seq == 7:
                verification = "明确失败"
                checksum = "sha256:11111111111111111111111111111111111111111111111111111111bad"
                receipt_no = "RCPT-CAP-V2-S07-FAILED"
                evidence_status = "校验不符"
            else:
                verification = "校验通过"
                checksum = f"sha256:{seq:064x}"
                receipt_no = f"RCPT-CAP-V2-S{seq:02d}"
                evidence_status = "证据完整"

            recorded_at = _shard_time(seq, 4 if seq == 4 else 6)
            item = {
                "shard_no": seq,
                "分片序号": seq,
                "shard_label": f"第{seq}片",
                "shard_ref": shard_ref,
                "关联分片": shard_ref,
                "shard_code": shard_code,
                "分片编号": shard_code,
                "pack_no": V2_PACK,
                "adopted_by_pack": True,
                "start_second": start,
                "end_second": end,
                "program_start": _iso(PROGRAM_START_DT + timedelta(seconds=start)),
                "program_end": _iso(PROGRAM_START_DT + timedelta(seconds=end)),
                "recording_no": recording,
                "source_credential_no": credential,
                "来源凭据编号": credential,
                "capture_receipt_no": receipt_no,
                "checksum": checksum,
                "校验和": checksum,
                "verification_status": verification,
                "校验状态": verification,
                "evidence_status": evidence_status,
                "bytes_available": True,
                "late_credential": False,
                "rework_no": "",
                "recordings": [],
            }
            if verification == "校验通过":
                item["recordings"].append({
                    "recording_no": recording,
                    "credential_no": credential,
                    "kind": "V2装包原录音",
                    "recorded_at": recorded_at,
                    "checksum": checksum,
                    "verification_status": "校验通过",
                    "interval_valid": True,
                    "checksum_valid": True,
                    "bytes_available": True,
                })
            shards.append(item)

            tracks.append({
                "track_no": f"AUD-V2-S{seq:02d}",
                "track_name": f"V2装包第{seq:02d}段音轨",
                "pack_no": V2_PACK,
                "shard_no": seq,
                "shard_label": f"第{seq}片",
                "shard_ref": shard_ref,
                "recording_no": recording,
                "source_credential_no": credential,
                "recorded_at": recorded_at,
                "duration_seconds": SHARD_SECONDS,
                "codec": "pcm_s16le",
                "sample_rate": "16000",
                "channels": "1",
                "adopted": True,
                "verification_status": verification,
                "bytes_available": True,
            })

            materials[credential] = {
                "material_no": credential,
                "credential_no": credential,
                "credential": f"source-credential.{credential.lower()}.proof",
                "token": f"source-credential.{credential.lower()}.proof",
                "recording_no": recording,
                "pack_no": V2_PACK,
                "shard_no": seq,
                "shard_ref": shard_ref,
                "kind": "V2装包原片/原录音",
                "recorded_at": recorded_at,
                "checksum": checksum,
                "verification_status": verification,
                "program_start": PROGRAM_START,
                "program_end": PROGRAM_END,
                "interval_valid": True,
                "bytes_available": True,
                "byte_status": "字节可取",
                "content_type": "audio/wav",
            }

        # 明确失败分片已有一张失败回执；它证明的是“校验失败”，不是缺回执。
        materials["CRED-STATUS-ONLY-S07"] = {
            "material_no": "CRED-STATUS-ONLY-S07",
            "credential_no": "CRED-STATUS-ONLY-S07",
            "recording_no": "REC-STATUS-ONLY-S07",
            "pack_no": V2_PACK,
            "shard_no": 7,
            "shard_ref": "MEDI-0001-S07",
            "kind": "只收到采集状态的材料",
            "recorded_at": _shard_time(7, 9),
            "checksum": "",
            "verification_status": "状态已收到",
            "program_start": PROGRAM_START,
            "program_end": PROGRAM_END,
            "interval_valid": True,
            "bytes_available": False,
            "byte_status": "材料不可用",
            "content_type": "application/json",
        }

        # V3 有自己的装包清单和补采回执；这些材料适用于 V3，但不能回补 V2。
        for v2_shard in list(shards):
            seq = int(v2_shard["shard_no"])
            shard = deepcopy(v2_shard)
            old_credential = shard["source_credential_no"]
            credential = old_credential.replace("CRED-PACK-V2", "CRED-PACK-V3")
            recording = f"REC-V3-S{seq:02d}-SUP" if seq == 4 else shard["recording_no"].replace("REC-V2", "REC-V3")
            receipt = "RCPT-CAP-V3-S04" if seq == 4 else f"RCPT-CAP-V3-S{seq:02d}"
            checksum = f"sha256:v3{seq:061x}"
            shard.update({
                "pack_no": V3_PACK,
                "source_credential_no": credential,
                "来源凭据编号": credential,
                "recording_no": recording,
                "capture_receipt_no": receipt,
                "checksum": checksum,
                "校验和": checksum,
                "verification_status": "校验通过",
                "校验状态": "校验通过",
                "evidence_status": "V3证据完整",
                "late_credential": False,
                "rework_no": "",
                "recordings": [{
                    "recording_no": recording,
                    "credential_no": credential,
                    "receipt_no": receipt,
                    "kind": "V3装包/补采用录音",
                    "recorded_at": _shard_time(seq, 11),
                    "checksum": checksum,
                    "verification_status": "校验通过",
                    "interval_valid": True,
                    "checksum_valid": True,
                    "bytes_available": True,
                }],
            })
            shards.append(shard)

            v2_material = materials[old_credential]
            material = deepcopy(v2_material)
            material.update({
                "material_no": credential,
                "credential_no": credential,
                "credential": f"source-credential.{credential.lower()}.proof",
                "token": f"source-credential.{credential.lower()}.proof",
                "pack_no": V3_PACK,
                "recording_no": recording,
                "receipt_no": receipt,
                "checksum": checksum,
                "verification_status": "校验通过",
                "bytes_available": True,
                "byte_status": "字节可取",
                "kind": "V3装包采用录音（不得用于V2补证）",
            })
            materials[credential] = material

        for v2_track in list(tracks):
            track = deepcopy(v2_track)
            seq = int(track["shard_no"])
            credential = track["source_credential_no"].replace("CRED-PACK-V2", "CRED-PACK-V3")
            track.update({
                "track_no": track["track_no"].replace("AUD-V2", "AUD-V3"),
                "pack_no": V3_PACK,
                "source_credential_no": credential,
                "recording_no": f"REC-V3-S{seq:02d}-SUP" if seq == 4 else track["recording_no"].replace("REC-V2", "REC-V3"),
                "verification_status": "校验通过",
            })
            tracks.append(track)

        packs = {
            V2_PACK: {
                "pack_no": V2_PACK,
                "display_pack_no": "SBPK-V2",
                "aliases": [V2_PACK, "SBPK-V2", "PKG-V2", "V2", "v2", "字幕包V2"],
                "version": "v2",
                "version_label": "V2",
                "media_source": MEDIA_SOURCE,
                "media_title": "年度技术峰会主题演讲实录",
                "program_start": PROGRAM_START,
                "program_end": PROGRAM_END,
                "total_shards": TOTAL_SHARDS,
                "dispute_no": "DPRT-20261126-V2",
                "assembly_note": "按V2装包清单实际采用的录音出具凭据；V3补采不在清单内。",
            },
            V3_PACK: {
                "pack_no": V3_PACK,
                "display_pack_no": "SBPK-V3",
                "aliases": [V3_PACK, "SBPK-V3", "PKG-V3", "V3", "v3", "字幕包V3"],
                "version": "v3",
                "version_label": "V3",
                "media_source": MEDIA_SOURCE,
                "media_title": "年度技术峰会主题演讲实录",
                "program_start": PROGRAM_START,
                "program_end": PROGRAM_END,
                "total_shards": TOTAL_SHARDS,
                "dispute_no": "",
                "assembly_note": "V3补采回执只适用于V3装包清单。",
            },
        }

        receipts: list[dict[str, Any]] = [
            {
                "receipt_no": "RCPT-CAP-V3-S04",
                "pack_no": V3_PACK,
                "requested_pack_no": V2_PACK,
                "shard_no": 4,
                "shard_ref": "MEDI-0001-S04",
                "recording_no": "REC-V3-S04-SUP",
                "batch": "V3补采",
                "recorded_at": "2026-09-03T10:04:11+08:00",
                "checksum": "sha256:v3supplement00000000000000000000000000000000000000000001",
                "verification_status": "校验通过",
                "bytes_available": True,
                "adopted_by_packs": [V3_PACK],
                "eligible_for_requested_pack": False,
                "applied": False,
                "report_count": 1,
                "count": 1,
                "unique_count": 1,
                "attempt_count": 1,
                "duplicate": False,
                "reason": "该回执属于V3补采，未被V2装包清单采用，不能给V2旧包补证。",
            },
            {
                "receipt_no": "RCPT-CAP-V2-S07-FAILED",
                "pack_no": V2_PACK,
                "shard_no": 7,
                "shard_ref": "MEDI-0001-S07",
                "recording_no": "REC-V2-S07-ORIG",
                "batch": "V2首发采集",
                "recorded_at": _shard_time(7, 6),
                "checksum": "sha256:11111111111111111111111111111111111111111111111111111111bad",
                "verification_status": "明确失败",
                "bytes_available": True,
                "adopted_by_packs": [V2_PACK],
                "eligible_for_requested_pack": True,
                "applied": True,
                "report_count": 1,
                "count": 1,
                "unique_count": 1,
                "attempt_count": 1,
                "duplicate": False,
                "reason": "校验和与采集端记录不一致。",
            },
        ]

        return {
            "packs": packs,
            "shards": shards,
            "tracks": tracks,
            "materials": materials,
            "receipts": receipts,
            "redeliveries": [],
            "claims": [],
            "settlements": [],
            "audit_events": [
                {
                    "time": "2026-11-26T15:40:00+08:00",
                    "type": "交付争议",
                    "message": "收到 SBPK-0002（V2）交付争议，需要按包号追查装包原片与缺证分片。",
                }
            ],
            "seq": {"redelivery": 0, "claim": 0, "task": 0},
        }

    # ------------------------------------------------------------------
    # Lookup helpers
    # ------------------------------------------------------------------
    def resolve_pack_no(self, pack_ref: str | None) -> str | None:
        ref = _norm(pack_ref)
        if not ref:
            return V2_PACK
        folded = ref.casefold().replace("字幕包", "").replace("包号", "").strip()
        for pack_no, pack in self.state["packs"].items():
            candidates = [pack_no, pack.get("display_pack_no", ""), pack.get("version", ""), pack.get("version_label", "")]
            candidates.extend(pack.get("aliases", []))
            if ref in candidates or folded in {_norm(x).casefold() for x in candidates}:
                return pack_no
        # 宽容解析：输入中明确出现 V2/V3，或直接给版本序号。
        if "v2" in folded or folded in {"2", "02"}:
            return V2_PACK
        if "v3" in folded or folded in {"3", "03"}:
            return V3_PACK
        return None

    def _shard(self, pack_no: str, shard_ref: Any) -> dict[str, Any] | None:
        ref = _norm(shard_ref)
        digits = "".join(ch for ch in ref if ch.isdigit())
        seq = int(digits) if digits else None
        for shard in self.state["shards"]:
            if shard["pack_no"] != pack_no:
                continue
            if seq is not None and shard["shard_no"] == seq:
                return shard
            if ref in {shard["shard_ref"], shard["shard_code"], shard["shard_label"]}:
                return shard
        return None

    def _redelivery(self, ref: str) -> dict[str, Any] | None:
        ref = _norm(ref)
        for item in self.state["redeliveries"]:
            if ref in {item["redelivery_no"], str(item["id"]), item.get("claim_no", "")}:
                return item
        return None

    def _material(self, ref: str) -> dict[str, Any] | None:
        ref = _norm(ref)
        return self.state["materials"].get(ref)

    # ------------------------------------------------------------------
    # Source view
    # ------------------------------------------------------------------
    def source_view(self, pack_ref: str | None) -> tuple[dict[str, Any] | None, str]:
        pack_no = self.resolve_pack_no(pack_ref)
        if pack_no is None:
            return None, f"未找到包号 {pack_ref} 对应的字幕包"
        pack = deepcopy(self.state["packs"][pack_no])
        shards = [deepcopy(s) for s in self.state["shards"] if s["pack_no"] == pack_no]
        tracks = [deepcopy(t) for t in self.state["tracks"] if t["pack_no"] == pack_no]
        receipts = [deepcopy(r) for r in self.state["receipts"] if r.get("pack_no") == pack_no or r.get("requested_pack_no") == pack_no]
        for receipt in receipts:
            eligible_for_view = pack_no in (receipt.get("adopted_by_packs") or [])
            receipt["eligible_for_requested_pack"] = eligible_for_view
            receipt["eligible_for_current_pack"] = eligible_for_view
            receipt["current_pack_reason"] = (
                "在当前包装包清单内，可用于当前包"
                if eligible_for_view
                else receipt.get("reason") or "回执未被当前包装包清单采用"
            )
        redeliveries = [deepcopy(r) for r in self.state["redeliveries"] if r.get("pack_no") == pack_no]
        settlements = [deepcopy(s) for s in self.state["settlements"] if s.get("pack_no") == pack_no]

        missing_verification = [s for s in shards if s["verification_status"] == "未取得校验"]
        failed_verification = [s for s in shards if s["verification_status"] == "明确失败"]
        supplemented = [s for s in shards if s.get("late_credential") and s["verification_status"] == "校验通过"]

        eligible_receipt_numbers = {
            r["receipt_no"] for r in receipts
            if r.get("eligible_for_requested_pack")
        }
        rejected_receipts = [r for r in receipts if not r.get("eligible_for_requested_pack", True)]

        payload = {
            "pack": pack,
            "pack_no": pack_no,
            "包号": pack_no,
            "display_pack_no": pack.get("display_pack_no"),
            "version_label": pack.get("version_label"),
            "program_interval": f'{pack["program_start"]} ~ {pack["program_end"]}',
            "tracks": tracks,
            "audio_tracks": tracks,
            "音轨": tracks,
            "shards": shards,
            "evidence_shards": shards,
            "分片明细": shards,
            "missing_evidence_shards": missing_verification + failed_verification,
            "缺证分片": missing_verification + failed_verification,
            "missing_verification_shards": missing_verification,
            "未取得校验": missing_verification,
            "failed_verification_shards": failed_verification,
            "明确失败": failed_verification,
            "supplemented_shards": supplemented,
            "source_credentials": [
                self.state["materials"][s["source_credential_no"]]
                for s in shards
                if s.get("source_credential_no") in self.state["materials"]
            ],
            "来源凭据": [
                self.state["materials"][s["source_credential_no"]]
                for s in shards
                if s.get("source_credential_no") in self.state["materials"]
            ],
            "receipts": receipts,
            "eligible_receipt_count": len(eligible_receipt_numbers),
            "rejected_receipts": rejected_receipts,
            "redeliveries": redeliveries,
            "settlements": settlements,
            "latest_settlement": settlements[-1] if settlements else None,
            "claims": [c for c in self.state["claims"] if c.get("pack_no") == pack_no],
            "claim_area": self._claim_area(pack_no),
            "rules": [
                "只认字幕包装包清单实际采用的片。",
                "V3的补采回执不能给V2旧包补证。",
                "同一采集回执补报只计一份。",
                "未取得校验与明确失败分别显示。",
            ],
        }
        return payload, "来源视图已生成"

    def _claim_area(self, pack_no: str) -> dict[str, Any]:
        claims = [deepcopy(c) for c in self.state["claims"] if c.get("pack_no") == pack_no]
        active = claims[-1] if claims else None
        unavailable = False
        if active:
            material = self.state["materials"].get(active.get("actual_material_no", ""))
            if material is not None and not material.get("bytes_available", True):
                unavailable = True
                active["bytes_available"] = False
                active["byte_status"] = "材料不可用"
                active["actual_byte_status"] = "材料不可用"
        return {
            "title": "领用区",
            "claims": claims,
            "active_claim": active,
            "material_unavailable": unavailable,
            "empty": active is None,
            "empty_text": "尚未开出或领用重投；请从缺证分片明细发起补做。",
        }

    # ------------------------------------------------------------------
    # Rework / claim / receipt / settlement
    # ------------------------------------------------------------------
    def create_rework(self, pack_ref: str | None, shard_ref: Any, payload: dict[str, Any] | None = None) -> tuple[dict[str, Any] | None, str, bool]:
        payload = payload or {}
        pack_no = self.resolve_pack_no(pack_ref or payload.get("pack_no") or payload.get("包号"))
        if pack_no is None:
            return None, "未找到对应字幕包", False
        shard = self._shard(pack_no, shard_ref or payload.get("shard_no") or payload.get("关联分片") or payload.get("分片"))
        if shard is None:
            return None, f"{pack_no} 未实际采用分片 {shard_ref}", False

        for existing in self.state["redeliveries"]:
            if existing["pack_no"] == pack_no and existing["shard_no"] == shard["shard_no"] and existing["status"] not in {"已结算", "已放弃"}:
                return existing, f"第{shard['shard_no']}片已有{existing['redelivery_no']}，当前{existing['status']}", True

        self.state["seq"]["redelivery"] += 1
        seq = self.state["seq"]["redelivery"]
        redelivery_no = _norm(payload.get("redelivery_no") or payload.get("重投编号")) or f"FRDL-SRC-{pack_no[-4:]}-S{shard['shard_no']:02d}-{seq:02d}"
        material_no = f"CRED-RD-{pack_no[-4:]}-S{shard['shard_no']:02d}-{seq:02d}"
        recording_no = f"REC-RD-{pack_no[-4:]}-S{shard['shard_no']:02d}-{seq:02d}"
        # 备用录音同样落在节目区间内，但录音时钟与原录音不同。
        recorded_at = _shard_time(shard["shard_no"], 18 + seq)
        material = {
            "material_no": material_no,
            "credential_no": material_no,
            "credential": f"redelivery-credential.{material_no.lower()}.claim",
            "token": f"redelivery-credential.{material_no.lower()}.claim",
            "recording_no": recording_no,
            "pack_no": pack_no,
            "shard_no": shard["shard_no"],
            "shard_ref": shard["shard_ref"],
            "kind": "重投可领用录音",
            "recorded_at": recorded_at,
            "checksum": f"sha256:rd{seq:061x}",
            "verification_status": "校验通过",
            "program_start": PROGRAM_START,
            "program_end": PROGRAM_END,
            "interval_valid": True,
            "checksum_valid": True,
            "bytes_available": not _truthy(payload.get("bytes_unavailable", False)),
            "byte_status": "字节可取",
            "content_type": "audio/wav",
        }
        if not material["bytes_available"]:
            material["byte_status"] = "材料不可用"
        self.state["materials"][material_no] = material
        shard["recordings"].append({
            "recording_no": recording_no,
            "credential_no": material_no,
            "kind": "重投可领用录音",
            "recorded_at": material["recorded_at"],
            "checksum": material["checksum"],
            "verification_status": "校验通过",
            "interval_valid": True,
            "checksum_valid": True,
            "bytes_available": material["bytes_available"],
        })

        entry = {
            "id": seq,
            "redelivery_no": redelivery_no,
            "pack_no": pack_no,
            "pack_label": self.state["packs"][pack_no]["version_label"],
            "shard_no": shard["shard_no"],
            "shard_label": shard["shard_label"],
            "shard_ref": shard["shard_ref"],
            "failure_stage": "采集凭据/校验",
            "failure_reason": shard["verification_status"],
            "source_credential_no": shard["source_credential_no"],
            "offered_material_no": material_no,
            "offered_recording_no": recording_no,
            "claimable_material_no": material_no,
            "status": "待领取",
            "claimable": True,
            "claimed": False,
            "claim_no": "",
            "usage_receipt_no": "",
            "transcribe_task_no": "",
            "settled": False,
            "settlement_no": "",
            "created_at": "2026-11-26T15:45:00+08:00",
            "claimed_at": "",
            "settled_at": "",
            "message": "重投已开出，材料可领取。",
        }
        self.state["redeliveries"].append(entry)
        shard["rework_no"] = redelivery_no
        self._sync_fail_redeliver(entry)
        return entry, f"{shard['shard_label']}的补做重投 {redelivery_no} 已开出，可领取", False

    def _sync_fail_redeliver(self, entry: dict[str, Any]) -> None:
        rows = store.rows("fail_redeliver")
        existing = next((r for r in rows if r.get("重投编号") == entry["redelivery_no"]), None)
        row = existing or {}
        if existing is None:
            row["id"] = max((int(r.get("id", 0)) for r in rows), default=0) + 1
            rows.append(row)
        row.update({
            "重投编号": entry["redelivery_no"],
            "关联分片": entry["shard_ref"],
            "失败阶段": entry["failure_stage"],
            "失败原因": entry["failure_reason"],
            "重投次数": "0",
            "重投策略": "来源视图仅补缺证片",
            "重投结论": "-",
            "重投时间": "-",
            "status": "待重投",
            "pending": True,
            "abnormal": True,
            "pack_no": entry["pack_no"],
            "领用状态": "可领取",
            "领用回执": "",
            "来源凭据": entry["source_credential_no"],
        })

    def _sync_transcribe_task(self, claim: dict[str, Any], settled: bool) -> None:
        """把领用回执同步成下一轮转写任务，便于跨模块核对实际材料。"""
        rows = store.rows("transcribe_task")
        task_no = claim["transcribe_task_no"]
        row = next((r for r in rows if r.get("任务编号") == task_no), None)
        if row is None:
            row = {
                "id": max((int(r.get("id", 0)) for r in rows), default=0) + 1,
                "任务编号": task_no,
            }
            rows.append(row)
        row.update({
            "status": "已产出" if settled else "转写中",
            "pending": not settled,
            "abnormal": False,
            "关联分片": claim["shard_ref"] if "shard_ref" in claim else f"MEDI-0001-S{claim['shard_no']:02d}",
            "转写引擎": "SourceTrace-NextRound",
            "语言设定": "zh-CN",
            "输出文本行数": "1" if settled else "0",
            "平均置信度": "0.96" if settled else "0.0",
            "转写耗时": "1" if settled else "0",
            "任务批次": claim["usage_receipt_no"],
            "领用回执": claim["usage_receipt_no"],
            "实际材料凭据": claim["actual_material_no"],
            "实际录音": claim["actual_recording_no"],
        })

    def claim(self, redelivery_ref: str, payload: dict[str, Any] | None = None) -> tuple[dict[str, Any] | None, str]:
        payload = payload or {}
        redelivery = self._redelivery(redelivery_ref)
        if redelivery is None:
            # 允许通过 pack + shard 定位最新补做单。
            pack_no = self.resolve_pack_no(payload.get("pack_no") or payload.get("包号"))
            shard = self._shard(pack_no, payload.get("shard_no") or payload.get("分片")) if pack_no else None
            if shard and shard.get("rework_no"):
                redelivery = self._redelivery(shard["rework_no"])
        if redelivery is None:
            return None, "可领取的重投单不存在"
        if redelivery["claimed"]:
            claim = next((c for c in self.state["claims"] if c["claim_no"] == redelivery["claim_no"]), None)
            return claim or redelivery, f"重投已被领取，领用回执 {redelivery['claim_no']} 已存在"

        self.state["seq"]["claim"] += 1
        seq = self.state["seq"]["claim"]
        claim_no = _norm(payload.get("claim_no") or payload.get("领用回执编号")) or f"CLM-{redelivery['redelivery_no']}"
        usage_no = _norm(payload.get("usage_receipt_no") or payload.get("领用回执")) or f"USE-{redelivery['redelivery_no']}"
        task_no = f"TRCB-NEXT-{redelivery['shard_ref']}"
        material_no = redelivery["claimable_material_no"]
        material = self.state["materials"][material_no]
        if _truthy(payload.get("bytes_unavailable", False)):
            material["bytes_available"] = False
            material["byte_status"] = "材料不可用"

        claim = {
            "id": seq,
            "claim_no": claim_no,
            "usage_receipt_no": usage_no,
            "redelivery_no": redelivery["redelivery_no"],
            "pack_no": redelivery["pack_no"],
            "shard_no": redelivery["shard_no"],
            "shard_ref": redelivery["shard_ref"],
            "shard_label": redelivery["shard_label"],
            "transcribe_task_no": task_no,
            "claimer": _norm(payload.get("claimer") or payload.get("领用方") or "next_transcribe_worker"),
            "claimed_at": _norm(payload.get("claimed_at")) or "2026-11-26T15:50:00+08:00",
            "actual_material_no": material_no,
            "actual_credential_no": material_no,
            "actual_recording_no": material["recording_no"],
            "actual_recorded_at": material["recorded_at"],
            "actual_checksum": material.get("checksum", ""),
            "byte_status": material.get("byte_status", "材料不可用" if not material.get("bytes_available", True) else "字节可取"),
            "bytes_available": material.get("bytes_available", True),
            "status": "已领取",
            "receipt_text": "下一轮转写领用回执",
        }
        self.state["claims"].append(claim)
        self._sync_transcribe_task(claim, settled=False)
        redelivery.update({
            "claimed": True,
            "claimable": False,
            "status": "重投中",
            "claim_no": claim_no,
            "usage_receipt_no": usage_no,
            "transcribe_task_no": task_no,
            "claimed_at": claim["claimed_at"],
        })
        rows = store.rows("fail_redeliver")
        row = next((r for r in rows if r.get("重投编号") == redelivery["redelivery_no"]), None)
        if row:
            row["status"] = "重投中"
            row["领用状态"] = "已领取"
            row["领用回执"] = usage_no
        return claim, f"重投已被 {claim['claimer']} 领取；下一轮转写领用回执为 {usage_no}"

    def report_receipt(self, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str, bool]:
        receipt_no = _norm(payload.get("receipt_no") or payload.get("回执编号") or payload.get("采集回执编号") or payload.get("idempotency_key"))
        if not receipt_no:
            return None, "缺少采集回执编号", False

        existing = next((r for r in self.state["receipts"] if r["receipt_no"] == receipt_no), None)
        if existing is not None:
            existing["attempt_count"] = int(existing.get("attempt_count", 1)) + 1
            existing["duplicate"] = True
            requested_pack_no = self.resolve_pack_no(
                payload.get("pack_no") or payload.get("包号") or payload.get("关联字幕包")
            ) or existing.get("requested_pack_no") or V2_PACK
            eligible_for_requested = requested_pack_no in (existing.get("adopted_by_packs") or [])
            existing["requested_pack_no"] = requested_pack_no
            existing["eligible_for_requested_pack"] = eligible_for_requested
            message = f"同一采集回执 {receipt_no} 已补报过，重复补报只计一份"
            if not eligible_for_requested:
                message += f"；按{requested_pack_no}核查，{existing.get('reason', '该回执不能用于当前包补证')}"
            return existing, message, True

        pack_no = self.resolve_pack_no(payload.get("pack_no") or payload.get("包号") or payload.get("关联字幕包"))
        scope_pack_no = self.resolve_pack_no(payload.get("source_pack_no") or payload.get("回执包号") or payload.get("adopted_pack_no")) or pack_no
        shard = self._shard(pack_no or V2_PACK, payload.get("shard_no") or payload.get("分片序号") or payload.get("关联分片") or payload.get("shard_ref"))
        shard_no = shard["shard_no"] if shard else int("".join(ch for ch in _norm(payload.get("shard_no") or payload.get("分片")) if ch.isdigit()) or 0) or None

        verification = _norm(payload.get("verification_status") or payload.get("校验状态") or ("校验通过" if _truthy(payload.get("verified", True)) else "明确失败"))
        bytes_available = payload.get("bytes_available", payload.get("byte_available", payload.get("has_bytes", True)))
        bytes_available = _truthy(bytes_available) if not isinstance(bytes_available, bool) else bytes_available
        adopted_by = payload.get("adopted_by_packs") or ([scope_pack_no] if scope_pack_no else [])
        if isinstance(adopted_by, str):
            adopted_by = [x.strip() for x in adopted_by.split(",") if x.strip()]

        requested_pack = pack_no or V2_PACK
        # 显式 V3/补采或回执适用包不是请求的 V2，均不得给 V2 补证。
        is_v3_scope = scope_pack_no == V3_PACK or "v3" in receipt_no.casefold() or "v3" in _norm(payload.get("batch")).casefold() or "V3" in _norm(payload.get("batch"))
        eligible = bool(
            shard is not None
            and requested_pack in adopted_by
            and not (is_v3_scope and requested_pack == V2_PACK)
            and _truthy(payload.get("adopted_by_requested_pack", True))
        )
        if is_v3_scope and requested_pack == V2_PACK:
            eligible = False

        receipt = {
            "receipt_no": receipt_no,
            "pack_no": scope_pack_no or requested_pack,
            "requested_pack_no": requested_pack,
            "shard_no": shard_no,
            "shard_ref": shard["shard_ref"] if shard else _norm(payload.get("关联分片")),
            "recording_no": _norm(payload.get("recording_no") or payload.get("录音编号")) or f"REC-{receipt_no}",
            "batch": _norm(payload.get("batch") or payload.get("补采批次")) or "迟到采集回执",
            "recorded_at": _norm(payload.get("recorded_at") or payload.get("录音时间")) or _shard_time(shard_no or 4, 4),
            "reported_at": _norm(payload.get("reported_at")) or "2026-11-26T15:55:00+08:00",
            "checksum": _norm(payload.get("checksum") or payload.get("校验和")),
            "verification_status": verification,
            "bytes_available": bytes_available,
            "adopted_by_packs": adopted_by,
            "eligible_for_requested_pack": eligible,
            "applied": False,
            "late": _truthy(payload.get("late", True)),
            "report_count": 1,
            "count": 1,
            "unique_count": 1,
            "attempt_count": 1,
            "duplicate": False,
            "reason": "" if eligible else "该回执未进入请求包的装包清单，不能给旧包补证。",
        }
        self.state["receipts"].append(receipt)

        if not eligible or shard is None:
            receipt["reason"] = receipt["reason"] or "回执缺少请求包装包采用关系。"
            return receipt, f"已登记回执 {receipt_no}，但它不能给 {requested_pack} 补证", False

        # 适用回执：更新对应分片和材料。同一 receipt_no 的幂等由前面的查重保证。
        receipt["applied"] = True
        is_pass = verification in {"校验通过", "通过", "passed"} or "通过" in verification
        shard["capture_receipt_no"] = receipt_no
        shard["checksum"] = receipt["checksum"] or shard["checksum"]
        shard["verification_status"] = "校验通过" if is_pass else "明确失败"
        shard["evidence_status"] = "迟到凭据已通过" if is_pass else "校验不符"
        shard["late_credential"] = receipt.get("late", False)
        recorded_dt = self._parse_dt(receipt["recorded_at"])
        interval_valid = PROGRAM_START_DT <= recorded_dt <= datetime(2026, 9, 1, 11, 0, tzinfo=CST) if recorded_dt else True
        recording = {
            "recording_no": receipt["recording_no"],
            "credential_no": shard["source_credential_no"],
            "receipt_no": receipt_no,
            "kind": "迟到的V2原采集录音",
            "recorded_at": receipt["recorded_at"],
            "checksum": receipt["checksum"],
            "verification_status": "校验通过" if is_pass else "明确失败",
            "interval_valid": interval_valid,
            "checksum_valid": is_pass,
            "bytes_available": bytes_available,
        }
        shard["recordings"] = [r for r in shard["recordings"] if r.get("receipt_no") != receipt_no]
        shard["recordings"].append(recording)
        material_no = shard["source_credential_no"]
        material = self.state["materials"].get(material_no)
        if material:
            material.update({
                "recording_no": receipt["recording_no"],
                "receipt_no": receipt_no,
                "recorded_at": receipt["recorded_at"],
                "checksum": receipt["checksum"] or material.get("checksum", ""),
                "verification_status": "校验通过" if is_pass else "明确失败",
                "interval_valid": interval_valid,
                "checksum_valid": is_pass,
                "bytes_available": bytes_available,
                "byte_status": "字节可取" if bytes_available else "材料不可用",
                "late_credential": True,
            })
        self._attach_time_comparison(shard)
        return receipt, f"采集回执 {receipt_no} 只计一份，已用于第{shard_no}片" + ("并通过校验" if is_pass else "，但校验明确失败"), True

    def report_late_original(self, redelivery_ref: str | None = None, payload: dict[str, Any] | None = None) -> tuple[dict[str, Any] | None, str]:
        payload = dict(payload or {})
        redelivery = self._redelivery(redelivery_ref or payload.get("redelivery_no") or "") if redelivery_ref else None
        pack_no = (redelivery or {}).get("pack_no") or self.resolve_pack_no(payload.get("pack_no") or "V2")
        shard_no = (redelivery or {}).get("shard_no") or int(payload.get("shard_no") or 4)
        shard = self._shard(pack_no, shard_no)
        if shard is None:
            return None, "未找到对应V2分片"
        payload.setdefault("receipt_no", "RCPT-CAP-V2-S04-LATE")
        payload.setdefault("pack_no", pack_no)
        payload.setdefault("shard_no", shard_no)
        payload.setdefault("recording_no", shard["recording_no"])
        payload.setdefault("recorded_at", _shard_time(shard_no, 4))
        payload.setdefault("checksum", "sha256:9f0000000000000000000000000000000000000000000000000000a4")
        payload.setdefault("verification_status", "校验通过")
        payload.setdefault("batch", "V2原采集迟到凭据")
        payload.setdefault("late", True)
        return self.report_receipt(payload)

    def _attach_time_comparison(self, shard: dict[str, Any]) -> None:
        times = [self._parse_dt(r.get("recorded_at")) for r in shard.get("recordings", [])]
        times = [t for t in times if t is not None]
        if len(times) >= 2:
            diff = abs(int((max(times) - min(times)).total_seconds()))
            shard["two_recordings"] = {
                "time_difference_seconds": diff,
                "times_are_different": diff > 0,
                "both_in_program_interval": all(PROGRAM_START_DT <= t <= datetime(2026, 9, 1, 11, 0, tzinfo=CST) for t in times),
                "both_checksum_valid": all(r.get("checksum_valid", r.get("verification_status") == "校验通过") for r in shard["recordings"]),
                "summary": f"两份录音时间有差别（相差{diff}秒），但都符合节目区间并通过校验。",
            }

    @staticmethod
    def _parse_dt(value: Any) -> datetime | None:
        text = _norm(value)
        if not text:
            return None
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None

    def settle(self, redelivery_ref: str, payload: dict[str, Any] | None = None) -> tuple[dict[str, Any] | None, str]:
        payload = payload or {}
        redelivery = self._redelivery(redelivery_ref)
        if redelivery is None:
            return None, "重投单不存在"
        if not redelivery["claimed"]:
            return None, "重投尚未被领用，不能结算"

        claim = next((c for c in self.state["claims"] if c["claim_no"] == redelivery["claim_no"]), None)
        shard = self._shard(redelivery["pack_no"], redelivery["shard_no"])
        original_material_no = shard["source_credential_no"] if shard else ""
        original_material = self.state["materials"].get(original_material_no, {})
        actual_material = self.state["materials"].get(redelivery["actual_material_no"] if "actual_material_no" in redelivery else redelivery["claimable_material_no"], {})
        if claim:
            actual_material = self.state["materials"].get(claim["actual_material_no"], actual_material)

        redelivery["settled"] = True
        redelivery["status"] = "已结算"
        redelivery["settled_at"] = "2026-11-26T16:10:00+08:00"
        redelivery["settlement_no"] = f"STL-{redelivery['redelivery_no']}"
        redelivery["message"] = "结算完成；可凭下一轮转写领用回执核对实际材料。"

        row = next((r for r in store.rows("fail_redeliver") if r.get("重投编号") == redelivery["redelivery_no"]), None)
        if row:
            row["status"] = "已补齐"
            row["pending"] = False
            row["重投结论"] = "已被下一轮转写领用并结算"
            row["重投时间"] = "2026-11-26"

        # 联动转写配额结算：该分片为 300 秒 = 5 分钟。
        quota_rows = store.rows("transcribe_quota")
        quota = next((r for r in quota_rows if r.get("来源渠道") == "跨平台内容分发渠道"), None)
        if quota:
            try:
                quota["已用分钟"] = str(int(float(quota.get("已用分钟", "0"))) + SHARD_SECONDS // 60)
            except ValueError:
                quota["已用分钟"] = "125"
            quota["最近结算"] = "2026-11-26 16:10"

        settlement = {
            "settlement_no": redelivery["settlement_no"],
            "redelivery_no": redelivery["redelivery_no"],
            "pack_no": redelivery["pack_no"],
            "shard_no": redelivery["shard_no"],
            "shard_label": redelivery["shard_label"],
            "claim_receipt": claim,
            "transcribe_usage_receipt_no": redelivery.get("usage_receipt_no"),
            "transcribe_task_no": redelivery.get("transcribe_task_no"),
            "actual_material": deepcopy(actual_material),
            "actual_recording_no": claim.get("actual_recording_no") if claim else redelivery.get("offered_recording_no"),
            "v2_original_material": deepcopy(original_material),
            "v2_original_credential_no": original_material_no,
            "can_open_v2_original": bool(original_material),
            "time_comparison": shard.get("two_recordings") if shard else None,
            "material_unavailable": not actual_material.get("bytes_available", True),
            "settled_at": redelivery["settled_at"],
            "message": "结算完成，返回采集审计来源视图可打开V2原片并核对领用回执",
        }
        self.state["settlements"].append(settlement)
        if claim is not None:
            self._sync_transcribe_task(claim, settled=True)
        return settlement, settlement["message"]

    def set_material_availability(self, material_ref: str, available: bool) -> tuple[dict[str, Any] | None, str]:
        material = self._material(material_ref)
        if material is None:
            return None, "材料不存在"
        material["bytes_available"] = available
        material["byte_status"] = "字节可取" if available else "材料不可用"
        for claim in self.state["claims"]:
            if claim.get("actual_material_no") == material_ref:
                claim["bytes_available"] = available
                claim["byte_status"] = material["byte_status"]
        for settlement in self.state["settlements"]:
            actual = settlement.get("actual_material") or {}
            if actual.get("credential_no") == material_ref or actual.get("material_no") == material_ref:
                actual["bytes_available"] = available
                actual["byte_status"] = material["byte_status"]
                settlement["actual_material"] = actual
                settlement["material_unavailable"] = not available
        return material, "材料字节状态已更新"

    def material_bytes(self, material_ref: str) -> tuple[dict[str, Any] | None, bytes | None, str]:
        material = self._material(material_ref)
        if material is None:
            return None, None, "材料不存在"
        if not material.get("bytes_available", True):
            material["byte_status"] = "材料不可用"
            return material, None, "材料不可用：只收到状态，字节地址不可取"
        # 返回一个最小 WAV 头 + 静音 PCM，便于前端 <audio> 直接打开。
        sample_rate = 16000
        duration = 1
        data_size = sample_rate * 2 * duration
        header = (
            b"RIFF" + (36 + data_size).to_bytes(4, "little") + b"WAVEfmt "
            + (16).to_bytes(4, "little") + (1).to_bytes(2, "little")
            + (1).to_bytes(2, "little") + sample_rate.to_bytes(4, "little")
            + (sample_rate * 2).to_bytes(4, "little") + (2).to_bytes(2, "little")
            + (16).to_bytes(2, "little") + b"data" + data_size.to_bytes(4, "little")
        )
        return material, header + b"\0" * data_size, "ok"


source_trace_service = SourceTraceService()
