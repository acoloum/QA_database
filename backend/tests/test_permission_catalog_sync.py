"""後端路由用到的權限，必須都能在「使用者管理 → 角色權限」畫面勾選。

畫面的權限清單是前端 adminPermissions.ts 的靜態清單；後端新增路由權限時若沒同步，
管理員就無法把該權限授予角色（曾發生 tolerance.view 等 6 個權限無法設定）。
"""
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ROUTES_DIR = REPO_ROOT / 'backend' / 'routes'
CATALOG = REPO_ROOT / 'src_frontend' / 'src' / 'pages' / 'admin' / 'adminPermissions.ts'

_DECORATOR = re.compile(r'@require_permissions?\(([^)]*)\)', re.S)
_PERMISSION = re.compile(r"""['"]([a-z_]+\.[a-z_]+)['"]""")
_CATALOG_KEY = re.compile(r"key:\s*'([a-z_]+\.[a-z_]+)'")


def _route_permissions() -> set[str]:
    found: set[str] = set()
    for path in ROUTES_DIR.glob('*.py'):
        for args in _DECORATOR.findall(path.read_text(encoding='utf-8')):
            found.update(_PERMISSION.findall(args))
    return found


def test_route_permissions_are_selectable_in_role_editor():
    route_permissions = _route_permissions()
    catalog = set(_CATALOG_KEY.findall(CATALOG.read_text(encoding='utf-8')))

    assert route_permissions, '沒有掃到任何路由權限，掃描規則可能失效'
    missing = sorted(route_permissions - catalog)
    assert missing == [], f'以下權限在角色編輯畫面無法勾選，請補進 adminPermissions.ts：{missing}'
