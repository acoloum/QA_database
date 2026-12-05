
from flask import Blueprint, jsonify, request, send_file
from ..services import list_export
from ..services.tolerance_service import ToleranceService
from ..utils import auth_required, api_error
from ..authorization import require_permission

tolerance_bp = Blueprint('tolerance', __name__)

@tolerance_bp.route('/api/tolerance/search', methods=['GET'])
@auth_required
@require_permission('tolerance.view')
def search_tolerance():
    """
    查詢公差資料
    ---
    tags:
      - Tolerance
    parameters:
      - name: material
        in: query
        type: string
        description: 材質 (模糊搜尋)
      - name: spec
        in: query
        type: string
        description: 規格 (模糊搜尋)
      - name: vendor_id
        in: query
        type: integer
        description: 廠商ID
      - name: page
        in: query
        type: integer
        default: 1
        description: 頁碼
      - name: page_size
        in: query
        type: integer
        default: 20
        description: 每頁筆數
    responses:
      200:
        description: 公差資料列表
        schema:
          type: object
          properties:
            success:
              type: boolean
            data:
              type: array
              items:
                type: object
            total:
              type: integer
            page:
              type: integer
            total_pages:
              type: integer
    """
    result = ToleranceService.search_tolerance(request.args)
    return jsonify(result)

@tolerance_bp.route('/api/tolerance/<int:id>', methods=['GET'])
@auth_required
@require_permission('tolerance.view')
def get_tolerance_detail(id):
    """
    獲取單筆公差詳細資料
    ---
    tags:
      - Tolerance
    parameters:
      - name: id
        in: path
        type: integer
        required: true
        description: 公差主檔ID
    responses:
      200:
        description: 公差詳細資料
        schema:
          type: object
          properties:
            success:
              type: boolean
            main:
              type: object
            details:
              type: array
              items:
                type: object
      404:
        description: 找不到資料
    """
    result = ToleranceService.get_tolerance_detail(id)
    return jsonify(result)

@tolerance_bp.route('/api/tolerance/add', methods=['POST'])
@auth_required
@require_permission('tolerance.manage')
def add_tolerance(current_user):
    """新增公差資料"""
    new_id = ToleranceService.add_tolerance(request.json, user_id=current_user.id)
    return jsonify({"success": True, "id": new_id})

@tolerance_bp.route('/api/tolerance/update/<int:id>', methods=['POST'])
@auth_required
@require_permission('tolerance.manage')
def update_tolerance(current_user, id):
    """更新公差資料"""
    try:
        ToleranceService.update_tolerance(id, request.json, user_id=current_user.id)
        return jsonify({"success": True})
    except ValueError as e:
        return api_error(str(e), 404, code="NOT_FOUND")

@tolerance_bp.route('/api/tolerance/delete/<int:id>', methods=['POST'])
@auth_required
@require_permission('tolerance.manage')
def delete_tolerance(current_user, id):
    """刪除公差資料"""
    ToleranceService.delete_tolerance(id, user_id=current_user.id)
    return jsonify({"success": True})

@tolerance_bp.route('/api/tolerance/options', methods=['GET'])
@auth_required
@require_permission('tolerance.view')
def get_tolerance_options():
    """獲取公差選項資料"""
    options = ToleranceService.get_options()
    return jsonify(options)

@tolerance_bp.route('/api/tolerance/export', methods=['GET'])
@auth_required
@require_permission('tolerance.view')
def export_tolerance_excel():
    """匯出現場查詢用的廠商公差一覽 Excel（每家廠商一個分頁）"""
    output = ToleranceService.export_excel(request.args)
    return send_file(output, as_attachment=True,
                     download_name=list_export.export_filename('廠商公差一覽'),
                     mimetype=list_export.XLSX_MIMETYPE)

@tolerance_bp.route('/api/tolerance/check', methods=['GET'])
@auth_required
@require_permission('tolerance.view')
def check_tolerance():
    """根據廠商+材質+規格查詢公差標準，用於出貨檢驗驗證"""
    result = ToleranceService.check_tolerance(request.args)
    return jsonify(result)
