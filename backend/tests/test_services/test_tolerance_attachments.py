"""公差管理「廠商圖面／規格」附件的權限、檔案類型與刪除連動測試。"""

from io import BytesIO

import pytest

from backend.models import Attachment, Role, User, VendorToleranceMain
from backend.services.attachment_service import _display_filename
from backend.services.tolerance_service import ToleranceService
from backend.storage.local import LocalStorage
from backend.utils import generate_token, hash_password


@pytest.fixture
def tolerance_headers(db_session):
    users = {}
    for code, permissions in {
        "tol_view": {"tolerance.view": True},
        "tol_manage": {"tolerance.view": True, "tolerance.manage": True},
        "capa_editor": {"capa.view": True, "capa.edit": True},
    }.items():
        db_session.add(Role(code=code, name=code, permissions=permissions))
        user = User(
            username=code,
            password=hash_password("pw12345678"),
            role=code,
            is_active=True,
        )
        db_session.add(user)
        users[code] = user
    db_session.commit()

    def headers(code):
        user = users[code]
        token = generate_token(user.id, user.username, user.role, user.token_version)
        return {"Authorization": f"Bearer {token}"}

    return headers


@pytest.fixture
def tolerance_id(db_session):
    main = VendorToleranceMain(material="6061-T6", spec="50*2*300")
    db_session.add(main)
    db_session.commit()
    return main.id


@pytest.fixture
def storage(app, tmp_path):
    app.config["STORAGE"] = LocalStorage(str(tmp_path / "uploads"))
    return app.config["STORAGE"]


def _upload(client, headers, entity_id, filename="drawing.pdf", content=b"%PDF-1.4"):
    return client.post(
        "/api/attachments/upload",
        data={
            "file": (BytesIO(content), filename),
            "entity_type": "tolerance",
            "entity_id": str(entity_id),
        },
        headers=headers,
        content_type="multipart/form-data",
    )


@pytest.mark.parametrize("filename", ["drawing.pdf", "photo.jpg", "scan.png"])
def test_tolerance_manage_can_upload_pdf_and_images(
    client, storage, tolerance_headers, tolerance_id, filename,
):
    response = _upload(client, tolerance_headers("tol_manage"), tolerance_id, filename)

    assert response.status_code == 201, response.get_json()
    body = response.get_json()
    assert body["entity_type"] == "tolerance"
    assert body["entity_id"] == tolerance_id


@pytest.mark.parametrize(
    ("uploaded", "expected"),
    [
        # 中文檔名不得被吃掉（secure_filename 會把非 ASCII 字元全部刪除）
        ("速聯-39X33.4.pdf", "速聯-39X33.4.pdf"),
        # 全中文主檔名也要保留，且副檔名不可消失
        ("圖面.pdf", "圖面.pdf"),
        # 只保留檔名本身，不得帶入路徑
        ("../../etc/速聯.pdf", "速聯.pdf"),
        # 控制字元與 Windows 不允許的字元要移除／取代
        ("速\x00聯:圖?.pdf", "速聯_圖_.pdf"),
    ],
)
def test_tolerance_upload_keeps_chinese_display_name(
    client, storage, tolerance_headers, tolerance_id, uploaded, expected,
):
    response = _upload(client, tolerance_headers("tol_manage"), tolerance_id, uploaded)

    assert response.status_code == 201, response.get_json()
    body = response.get_json()
    assert body["file_name"] == expected
    # 實體檔仍以 UUID 命名，只保留白名單內的副檔名
    assert body["file_path"].endswith(".pdf")
    assert "速聯" not in body["file_path"]

    downloaded = client.get(
        f"/api/attachments/{body['id']}/download",
        headers=tolerance_headers("tol_manage"),
    )
    assert downloaded.status_code == 200
    assert "filename*=UTF-8''" in downloaded.headers["Content-Disposition"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # 舊瀏覽器送的 Windows 完整路徑（multipart 測試客戶端會吃掉反斜線，故直接測函式）
        ("C:\\SCAN\\速聯-39X33.4.pdf", "速聯-39X33.4.pdf"),
        # RTL 覆寫字元可把「gpj.pdf」偽裝成看似 .jpg 的名稱
        ("圖\u202egpj.pdf", "圖gpj.pdf"),
        ("  .速聯.pdf. ", "速聯.pdf"),
        ("", "unnamed"),
        (None, "unnamed"),
        ("...", "unnamed"),
    ],
)
def test_display_filename_cleans_without_dropping_chinese(raw, expected):
    assert _display_filename(raw) == expected


@pytest.mark.parametrize("filename", ["spec.xlsx", "notes.txt", "spec.docx"])
def test_tolerance_rejects_non_pdf_or_image_files(
    client, storage, tolerance_headers, tolerance_id, filename,
):
    """公差附件只收廠商圖面／規格的 PDF 與圖片，其他共用允許類型也要擋下。"""
    response = _upload(client, tolerance_headers("tol_manage"), tolerance_id, filename)

    assert response.status_code == 400
    assert Attachment.query.count() == 0


def test_tolerance_upload_rejects_missing_tolerance(
    client, storage, tmp_path, tolerance_headers,
):
    response = _upload(client, tolerance_headers("tol_manage"), 999999)

    assert response.status_code == 400
    assert Attachment.query.count() == 0
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


def test_tolerance_view_can_list_and_download_but_not_upload_or_delete(
    client, storage, tolerance_headers, tolerance_id,
):
    created = _upload(client, tolerance_headers("tol_manage"), tolerance_id).get_json()
    view = tolerance_headers("tol_view")

    listed = client.get(
        f"/api/attachments?entity_type=tolerance&entity_id={tolerance_id}",
        headers=view,
    )
    downloaded = client.get(f"/api/attachments/{created['id']}/download", headers=view)
    forbidden_upload = _upload(client, view, tolerance_id)
    forbidden_delete = client.delete(f"/api/attachments/{created['id']}", headers=view)

    assert listed.status_code == 200
    assert [item["id"] for item in listed.get_json()] == [created["id"]]
    assert downloaded.status_code == 200
    assert downloaded.data == b"%PDF-1.4"
    assert forbidden_upload.status_code == 403
    assert forbidden_delete.status_code == 403


def test_other_module_edit_permission_cannot_touch_tolerance_attachments(
    client, storage, tolerance_headers, tolerance_id,
):
    """capa.edit 能通過路由的 any 權限閘門，但不得因此寫入公差附件。"""
    response = _upload(client, tolerance_headers("capa_editor"), tolerance_id)
    listed = client.get(
        f"/api/attachments?entity_type=tolerance&entity_id={tolerance_id}",
        headers=tolerance_headers("capa_editor"),
    )

    assert response.status_code == 403
    assert listed.status_code == 403


def test_tolerance_manage_can_delete_own_attachment(
    client, storage, tolerance_headers, tolerance_id,
):
    headers = tolerance_headers("tol_manage")
    created = _upload(client, headers, tolerance_id).get_json()

    deleted = client.delete(f"/api/attachments/{created['id']}", headers=headers)

    assert deleted.status_code == 200
    assert storage.exists(created["file_path"]) is False


def test_deleting_tolerance_removes_its_attachments_and_files(
    client, storage, db_session, tolerance_headers, tolerance_id,
):
    created = _upload(client, tolerance_headers("tol_manage"), tolerance_id).get_json()
    assert storage.exists(created["file_path"]) is True

    ToleranceService.delete_tolerance(tolerance_id)

    assert Attachment.query.filter_by(entity_type="tolerance").count() == 0
    assert storage.exists(created["file_path"]) is False


def test_deleting_tolerance_still_succeeds_when_file_cleanup_fails(
    client, storage, monkeypatch, tolerance_headers, tolerance_id,
):
    """實體檔清不掉不應擋住公差刪除；資料列已隨交易移除，只留下孤兒檔。"""
    _upload(client, tolerance_headers("tol_manage"), tolerance_id)

    def fail_delete(_rel_path):
        raise OSError("forced storage delete failure")

    monkeypatch.setattr(storage, "delete", fail_delete)

    assert ToleranceService.delete_tolerance(tolerance_id) is True
    assert Attachment.query.filter_by(entity_type="tolerance").count() == 0
