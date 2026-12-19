"""CAPA 同類問題：依來源單的廠商／客戶、材質、規格、不良類別找出以前開過的 CAPA。

用途：開立或處理 CAPA 時，參考過去同類問題當時找到的根本原因與對策，
並提醒「已結案的同類問題又發生」代表當時的對策可能無效。
"""
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from ..models import CorrectiveAction, CustomerComplaint, NCMR
from .capa_service import CAPAService

# 至少要符合幾項條件才算同類，且須包含「問題本身」的特徵（不良類別或規格）：
# 同客戶買同一種常見材質（例：6061-F）但不良完全不同，不算同類
MIN_MATCHES = 2
CORE_REASONS = frozenset({'同不良類別', '同規格'})
# 回傳筆數上限
SIMILAR_LIMIT = 5
# 掃描最近幾張 CAPA（清單需有界；依序號新到舊）
SCAN_LIMIT = 500

_MATERIAL_SPLIT = re.compile(r'[、，,/／;；\s]+')
_SPEC_TIMES = re.compile(r'[x×X＊]')


@dataclass(frozen=True)
class _Profile:
    """來源單的比對特徵（皆已正規化）。"""
    source_type: str
    party: str
    materials: frozenset
    spec: str
    category: str


def _norm(value: Optional[str]) -> str:
    return (value or '').strip().lower()


def _norm_spec(value: Optional[str]) -> str:
    """規格比對忽略空白與乘號寫法（x、×、＊ 視同 *）。"""
    return _SPEC_TIMES.sub('*', re.sub(r'\s+', '', value or '')).lower()


def _materials(value: Optional[str]) -> frozenset:
    """材質可能一欄多個（例：6061-F、6066-O），拆開後任一相同即算符合。"""
    return frozenset(t for t in (_norm(x) for x in _MATERIAL_SPLIT.split(value or '')) if t)


def _profile(source: Any) -> Optional[_Profile]:
    if isinstance(source, NCMR):
        return _Profile('ncmr', _norm(source.vendor), _materials(source.material),
                        _norm_spec(source.product_info), _norm(source.defect_category))
    if isinstance(source, CustomerComplaint):
        return _Profile('complaint', _norm(source.customer), _materials(source.material),
                        _norm_spec(source.spec), _norm(source.defect_category))
    return None


def _match_reasons(base: _Profile, other: _Profile) -> List[str]:
    reasons = []
    if base.party and base.party == other.party:
        reasons.append('同廠商／客戶')
    if base.materials & other.materials:
        reasons.append('同材質')
    if base.spec and base.spec == other.spec:
        reasons.append('同規格')
    # NCMR 與客訴的不良類別代碼體系不同，只比對同種來源
    if base.category and base.source_type == other.source_type and base.category == other.category:
        reasons.append('同不良類別')
    return reasons


def _source_of(ca: CorrectiveAction, ncmr_map: Dict[int, NCMR],
               complaint_map: Dict[int, CustomerComplaint]) -> Any:
    kind, sid = CAPAService._list_source_key(ca)
    if sid is None:
        return None
    if kind == 'ncmr':
        return ncmr_map.get(sid)
    if kind == 'complaint':
        return complaint_map.get(sid)
    return None


def similar_capas(capa_id: int) -> Optional[List[Dict[str, Any]]]:
    """此 CAPA 的同類問題（符合條件多者優先，其次新到舊）；CAPA 不存在時回傳 None。

    同類：廠商／客戶、材質、規格、不良類別至少兩項相同，且其中包含不良類別或規格。"""
    ca = CorrectiveAction.active_query().filter_by(id=capa_id).first()
    if not ca:
        return None
    base_maps = CAPAService._load_list_sources([ca])
    base = _profile(_source_of(ca, *base_maps))
    if base is None:
        return []

    candidates = (
        CorrectiveAction.active_query()
        .filter(CorrectiveAction.id != ca.id)
        .order_by(CorrectiveAction.id.desc())
        .limit(SCAN_LIMIT)
        .all()
    )
    ncmr_map, complaint_map = CAPAService._load_list_sources(candidates)

    scored = []
    for other in candidates:
        source = _source_of(other, ncmr_map, complaint_map)
        profile = _profile(source)
        if profile is None:
            continue
        reasons = _match_reasons(base, profile)
        if len(reasons) >= MIN_MATCHES and CORE_REASONS.intersection(reasons):
            scored.append((len(reasons), other.id, other, source, reasons))

    scored.sort(key=lambda row: (-row[0], -row[1]))
    return [_to_item(other, source, reasons) for _, _, other, source, reasons in scored[:SIMILAR_LIMIT]]


def _to_item(ca: CorrectiveAction, source: Any, reasons: List[str]) -> Dict[str, Any]:
    is_ncmr = isinstance(source, NCMR)
    return {
        'id': ca.id,
        'no': ca.eight_d_number,
        'status': ca.status,
        'created_at': ca.created_at.date().isoformat() if ca.created_at else None,
        'close_date': ca.d8_close_date.isoformat() if ca.d8_close_date else None,
        'source_type': 'ncmr' if is_ncmr else 'complaint',
        'source_no': source.ncmr_number if is_ncmr else source.complaint_no,
        'party': source.vendor if is_ncmr else source.customer,
        'material': source.material,
        'spec': source.product_info if is_ncmr else source.spec,
        'defect_category': source.defect_category,
        'description': source.description,
        'reasons': reasons,
        # D4／D5 新欄位優先，舊單據只填在舊欄位時退回
        'root_cause': ca.d4_root_cause or ca.d4,
        'action': ca.d5_action or ca.d5,
        'follow_up_verdict': ca.follow_up_verdict,
    }
