from typing import Literal

from lib.contracts import (contract_columns, contract_primary_key, enum, fixture_valid, logical_type,
                           migration_matches, valid_contract, version)
from lib.types import Approval, Change, CiResult, Contract, Migration, Ownership


def classify_changes(base: Contract, proposed: Contract) -> list[Change]:
    """Nhận hợp đồng ODCS base và candidate đã đọc.
    Trả danh sách Change có trường, dạng thay đổi và mức tương thích.
    Đổi tên được biểu diễn bằng hai thay đổi. Xét cả enum, khóa chính và mô tả.
    Đổi status thành order_status từ 1.4.0 lên 1.5.0 tạo 2 thay đổi phá tương thích.
    kind thuộc REMOVE, ADD, TYPE, REQUIRED, ENUM, DESCRIPTION, CLASSIFICATION, PRIMARY_KEY.
    classification là BREAKING hoặc COMPATIBLE theo docs/CONTRACT_RULES.md.
    Phần cột mất và cột thêm đã cấp sẵn. Cần bổ sung cột chung và khóa chính.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch4 s32–s44, Ch6 s59–s66 và s95.
    """
    old, new = contract_columns(base), contract_columns(proposed)
    changes = []
    for field in sorted(old.keys() - new.keys()):
        changes.append(Change(field, "REMOVE", "BREAKING", old[field]))
    for field in sorted(new.keys() - old.keys()):
        classification = "BREAKING" if new[field].get("required") else "COMPATIBLE"
        changes.append(Change(field, "ADD", classification, after=new[field]))
    # Cột chung: dùng logical_type, enum, required, description, classification.
    # Khóa chính: so contract_primary_key(base) với contract_primary_key(proposed).
    for field in sorted(old.keys() & new.keys()):
        a, b = old[field], new[field]
        type_a, type_b = logical_type(a), logical_type(b)
        if type_a != type_b:
            widened = (type_a, type_b) == ("int", "bigint")
            changes.append(Change(field, "TYPE", "COMPATIBLE" if widened else "BREAKING", type_a, type_b))
        req_a, req_b = bool(a.get("required")), bool(b.get("required"))
        if req_a != req_b:
            changes.append(Change(field, "REQUIRED", "BREAKING" if req_b else "COMPATIBLE", req_a, req_b))
        enum_a, enum_b = enum(a), enum(b)
        if enum_a != enum_b:
            widened = enum_a is not None and (enum_b is None or set(enum_a) <= set(enum_b))
            changes.append(Change(field, "ENUM", "COMPATIBLE" if widened else "BREAKING", enum_a, enum_b))
        if a.get("description") != b.get("description"):
            changes.append(Change(field, "DESCRIPTION", "COMPATIBLE", a.get("description"), b.get("description")))
        if a.get("classification") != b.get("classification"):
            changes.append(Change(field, "CLASSIFICATION", "COMPATIBLE",
                                  a.get("classification"), b.get("classification")))
    key_a, key_b = contract_primary_key(base), contract_primary_key(proposed)
    if key_a != key_b:
        changes.append(Change("primary_key", "PRIMARY_KEY", "BREAKING", key_a, key_b))
    return changes


def required_bump(changes: list[Change]) -> Literal["major", "minor", "patch"]:
    """Nhận danh sách Change từ phép so hợp đồng.
    Trả major, minor hoặc patch tối thiểu theo thay đổi nghiêm trọng nhất.
    Danh sách rỗng có mức tối thiểu patch.
    Thêm 1 cột optional và sửa 1 mô tả yêu cầu minor, ví dụ 1.4.0 lên 1.5.0.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch4 s32–s44, Ch6 s59–s66 và s95.
    """
    if any(c.classification == "BREAKING" for c in changes):
        return "major"
    if any(c.kind != "DESCRIPTION" for c in changes):
        return "minor"
    return "patch"


def contract_gate(base: Contract, proposed: Contract, migration: Migration | None,
                  trusted_approvals: list[Approval], ownership: Ownership,
                  rows: list[dict[str, object]]) -> CiResult:
    """Nhận base, candidate, migration tùy chọn, registry phê duyệt tin cậy, ownership và các hàng fixture.
    Trả CiResult(decision, reason, fixture_check, changes). decision là PASS hoặc BLOCK.
    reason theo bảng "Thứ tự quyết định" trong docs/CONTRACT_RULES.md. Hai reason khi PASS là
    COMPATIBLE_CHANGE (không tăng major) và MIGRATION_VERIFIED (tăng major).
    fixture_check là SKIPPED khi chưa chạy fixture, PASS hoặc FAIL khi đã chạy.
    version(contract) trả bộ số (major, minor, patch). migration_matches và fixture_valid
    được cấp sẵn trong lib/contracts.py.
    Kiểm hình dạng và phiên bản trước khi kiểm phê duyệt, migration và fixture. Fixture rỗng không xác nhận migration.
    Đổi cột ở 1.5.0 bị BLOCK. Candidate 2.0.0 cần đủ phê duyệt khớp digest và fixture đạt.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch4 s32–s44, Ch6 s59–s66 và s95.
    """
    if (not valid_contract(base) or not valid_contract(proposed)
            or base.document["id"] != proposed.document["id"]):
        return CiResult("BLOCK", "INVALID_CONTRACT")
    changes = classify_changes(base, proposed)
    bump = required_bump(changes)
    old_v, new_v = version(base), version(proposed)
    major_up = new_v[0] > old_v[0]
    if bump == "major" and not major_up:
        return CiResult("BLOCK", "BREAKING_REQUIRES_MAJOR", "SKIPPED", changes)
    enough = {"major": major_up, "minor": new_v[:2] > old_v[:2], "patch": new_v > old_v}[bump]
    if not enough:
        return CiResult("BLOCK", "VERSION_BUMP_TOO_SMALL", "SKIPPED", changes)
    if major_up:
        to_version = proposed.document["version"]
        approved = {a.consumer_id for a in trusted_approvals
                    if a.to_version == to_version and a.candidate_sha256 == proposed.sha256}
        if not ownership.required_consumers <= approved:
            return CiResult("BLOCK", "MISSING_CONSUMER_APPROVAL", "SKIPPED", changes)
        if not migration_matches(base, proposed, migration):
            return CiResult("BLOCK", "MIGRATION_MISMATCH", "SKIPPED", changes)
        if not fixture_valid(proposed, rows, migration):
            return CiResult("BLOCK", "FIXTURE_FAILED", "FAIL", changes)
        return CiResult("PASS", "MIGRATION_VERIFIED", "PASS", changes)
    if not fixture_valid(proposed, rows):
        return CiResult("BLOCK", "FIXTURE_FAILED", "FAIL", changes)
    return CiResult("PASS", "COMPATIBLE_CHANGE", "PASS", changes)
