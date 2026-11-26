"""交付争议来源追查接口。

为了兼容不同调用习惯，同一能力同时暴露 source-trace、source-view 和
media_audit/source-view 等路径别名；业务判断只调用 SourceTraceService。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from app.services.source_trace import source_trace_service

router = APIRouter(prefix="/api", tags=["交付来源追查"])


async def _json(request: Request) -> dict[str, Any]:
    try:
        data = await request.json()
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _ok(message: str, **extra: Any) -> dict[str, Any]:
    return {"ok": True, "message": message, **extra}


def _json_error(message: str, status_code: int) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"ok": False, "message": message})


# ---------------------------------------------------------------------------
# Source views
# ---------------------------------------------------------------------------
@router.get("/source-trace")
@router.get("/source_trace")
@router.get("/source-trace/view")
@router.get("/source-view")
@router.get("/media_audit/source-view")
@router.get("/media_audit/source")
@router.get("/media_audit/sources")
def source_view_query(
    request: Request,
    pack_no: str | None = None,
    pack: str | None = None,
    q: str | None = None,
) -> dict[str, Any]:
    query = request.query_params
    pack_ref = (
        pack_no or pack or q
        or query.get("packNo") or query.get("pack_number") or query.get("packageNo")
        or query.get("package_no") or query.get("字幕包编号") or query.get("包号")
    )
    data, message = source_trace_service.source_view(pack_ref)
    if data is None:
        return _json_error(message, 404)
    return _ok(message, data=data, view=data)


@router.get("/source-trace/packs/{pack_ref}")
@router.get("/source_trace/packs/{pack_ref}")
@router.get("/source-trace/view/{pack_ref}")
@router.get("/source-view/{pack_ref}")
@router.get("/media_audit/source-view/{pack_ref}")
@router.get("/media_audit/source/{pack_ref}")
@router.get("/media_audit/sources/{pack_ref}")
def source_view_path(pack_ref: str) -> dict[str, Any]:
    data, message = source_trace_service.source_view(pack_ref)
    if data is None:
        return _json_error(message, 404)
    return _ok(message, data=data, view=data)


@router.get("/source-trace/packs/{pack_ref}/credentials")
@router.get("/source_trace/packs/{pack_ref}/credentials")
def pack_credentials(pack_ref: str) -> dict[str, Any]:
    data, message = source_trace_service.source_view(pack_ref)
    if data is None:
        return _json_error(message, 404)
    return _ok("来源凭据已按装包录音出具", items=data["source_credentials"], credentials=data["source_credentials"])


@router.get("/source-trace/packs/{pack_ref}/tracks")
@router.get("/source_trace/packs/{pack_ref}/tracks")
def pack_tracks(pack_ref: str) -> dict[str, Any]:
    data, message = source_trace_service.source_view(pack_ref)
    if data is None:
        return _json_error(message, 404)
    return _ok("装包音轨已读取", items=data["tracks"], tracks=data["tracks"])


@router.get("/source-trace/packs/{pack_ref}/missing-shards")
@router.get("/source_trace/packs/{pack_ref}/missing-shards")
def pack_missing_shards(pack_ref: str) -> dict[str, Any]:
    data, message = source_trace_service.source_view(pack_ref)
    if data is None:
        return _json_error(message, 404)
    return _ok(
        "缺证分片已读取",
        items=data["missing_evidence_shards"],
        missing_verification=data["missing_verification_shards"],
        failed_verification=data["failed_verification_shards"],
    )


@router.post("/source-trace/reset")
def reset_demo_state() -> dict[str, Any]:
    source_trace_service.reset()
    return _ok("来源追查演示状态已重置")


# ---------------------------------------------------------------------------
# Capture receipts
# ---------------------------------------------------------------------------
@router.get("/source-trace/capture-receipts")
def list_receipts() -> dict[str, Any]:
    return _ok("采集回执已读取", items=source_trace_service.state["receipts"])


@router.post("/source-trace/capture-receipts")
@router.post("/source-trace/receipts")
@router.post("/capture_receipt")
@router.post("/capture_receipts")
async def report_receipt(request: Request) -> Any:
    payload = await _json(request)
    receipt, message, applied = source_trace_service.report_receipt(payload)
    if receipt is None:
        return _json_error(message, 422)
    return _ok(message, entry=receipt, receipt=receipt, applied=applied, duplicate=bool(receipt.get("duplicate")))


@router.post("/source-trace/redeliveries/{redelivery_ref}/late-receipt")
async def late_receipt(redelivery_ref: str, request: Request) -> Any:
    payload = await _json(request)
    receipt, message, applied = source_trace_service.report_late_original(redelivery_ref, payload)
    if receipt is None:
        return _json_error(message, 404)
    return _ok(message, receipt=receipt, applied=applied)


# ---------------------------------------------------------------------------
# Rework and claim
# ---------------------------------------------------------------------------
@router.post("/source-trace/packs/{pack_ref}/shards/{shard_ref}/rework")
@router.post("/source_trace/packs/{pack_ref}/shards/{shard_ref}/rework")
@router.post("/source-view/packs/{pack_ref}/shards/{shard_ref}/rework")
@router.post("/media_audit/source-view/packs/{pack_ref}/shards/{shard_ref}/rework")
async def rework_from_path(pack_ref: str, shard_ref: str, request: Request) -> Any:
    payload = await _json(request)
    entry, message, existing = source_trace_service.create_rework(pack_ref, shard_ref, payload)
    if entry is None:
        return _json_error(message, 404)
    return _ok(message, entry=entry, redelivery=entry, existing=existing)


@router.post("/source-trace/redeliveries")
@router.post("/fail_redeliver/source-rework")
async def rework_from_body(request: Request) -> Any:
    payload = await _json(request)
    entry, message, existing = source_trace_service.create_rework(
        payload.get("pack_no") or payload.get("包号"),
        payload.get("shard_no") or payload.get("shard_ref") or payload.get("关联分片"),
        payload,
    )
    if entry is None:
        return _json_error(message, 404)
    return _ok(message, entry=entry, redelivery=entry, existing=existing)


@router.post("/source-trace/redeliveries/{redelivery_ref}/claim")
@router.post("/source-trace/claims/{redelivery_ref}/claim")
async def claim_redelivery(redelivery_ref: str, request: Request) -> Any:
    payload = await _json(request)
    claim, message = source_trace_service.claim(redelivery_ref, payload)
    if claim is None:
        return _json_error(message, 404)
    return _ok(message, entry=claim, claim=claim)


@router.post("/source-trace/claims")
async def claim_from_body(request: Request) -> Any:
    payload = await _json(request)
    ref = payload.get("redelivery_no") or payload.get("redelivery_id") or payload.get("id") or ""
    claim, message = source_trace_service.claim(str(ref), payload)
    if claim is None:
        return _json_error(message, 404)
    return _ok(message, entry=claim, claim=claim)


@router.post("/source-trace/redeliveries/{redelivery_ref}/settle")
async def settle_redelivery(redelivery_ref: str, request: Request) -> Any:
    payload = await _json(request)
    settlement, message = source_trace_service.settle(redelivery_ref, payload)
    if settlement is None:
        return _json_error(message, 409)
    return _ok(message, settlement=settlement, entry=settlement)


# ---------------------------------------------------------------------------
# Materials / bytes
# ---------------------------------------------------------------------------
@router.get("/source-trace/materials/{material_ref}")
@router.get("/source-view/materials/{material_ref}")
def material_detail(material_ref: str) -> Any:
    material = source_trace_service._material(material_ref)
    if material is None:
        return _json_error("材料不存在", 404)
    return _ok("材料凭据已读取", material=material, data=material)


@router.get("/source-trace/materials/{material_ref}/bytes")
@router.get("/source-view/materials/{material_ref}/bytes")
def material_bytes(material_ref: str) -> Any:
    material, content, message = source_trace_service.material_bytes(material_ref)
    if material is None or content is None:
        return JSONResponse(
            status_code=502,
            content={"ok": False, "message": message, "material": material, "byte_status": "材料不可用"},
        )
    return Response(content=content, media_type=material.get("content_type", "audio/wav"))


@router.post("/source-trace/materials/{material_ref}/availability")
async def set_availability(material_ref: str, request: Request) -> Any:
    payload = await _json(request)
    available = payload.get("bytes_available", payload.get("available", True))
    if isinstance(available, str):
        available = available.casefold() not in {"false", "0", "否", "不可用"}
    material, message = source_trace_service.set_material_availability(material_ref, bool(available))
    if material is None:
        return _json_error(message, 404)
    return _ok(message, material=material)
