import hashlib
import logging
import random
import time
from typing import Optional

import requests

logger = logging.getLogger(__name__)

# ---------- constants ----------
SIGN_KEY = "tiebaclient!!!"
TBS_URL = "https://tieba.baidu.com/dc/common/tbs"
LIKE_URL = "https://c.tieba.baidu.com/c/f/forum/like"
SIGN_URL = "https://c.tieba.baidu.com/c/c/forum/sign"
FAVORITES_RETRY_DELAYS = (60, 180)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/95.0.4638.69 Safari/537.36"
    ),
}

BASE_SIGN_DATA = {
    "_client_type": "2",
    "_client_version": "9.7.8.0",
    "_phone_imei": "000000000000000",
    "model": "MI+5",
    "net_type": "1",
}


class FavoritesError(RuntimeError):
    """未能取得完整的关注列表。"""


def _parse_favorites_page(result: Optional[dict]) -> tuple[list[dict], bool]:
    if not isinstance(result, dict):
        raise FavoritesError("没有收到有效响应")
    if str(result.get("error_code", "0")) != "0":
        raise FavoritesError("贴吧接口返回错误，请检查登录状态")
    groups = result.get("forum_list")
    if not isinstance(groups, dict):
        raise FavoritesError("响应缺少有效的 forum_list")

    page = []
    for key in ("non-gconforum", "gconforum"):
        items = groups.get(key) or []
        if isinstance(items, dict):
            items = [items]
        if not isinstance(items, list):
            raise FavoritesError("关注列表格式错误")
        for item in items:
            if not isinstance(item, dict) or not item.get("id") or not item.get("name"):
                raise FavoritesError("贴吧信息缺少 ID 或名称")
            page.append(item)

    if not page:
        raise FavoritesError("关注列表为空")
    has_more = result.get("has_more", "0")
    if has_more not in ("0", "1", 0, 1):
        raise FavoritesError("分页标记无效")
    return page, has_more in ("1", 1)


# ---------- client ----------
class TiebaClient:
    """
    百度贴吧签到客户端
    """

    def __init__(self, bduss: str) -> None:
        if not bduss:
            raise ValueError("BDUSS 不能为空")
        self.bduss = bduss
        self._session: Optional[requests.Session] = None

    # -- session 惰性初始化 --
    @property
    def session(self) -> requests.Session:
        if self._session is None:
            self._session = requests.Session()
            self._session.headers.update(HEADERS)
            # 将 BDUSS 注入 Cookie，否则服务端收不到认证信息
            requests.utils.add_dict_to_cookiejar(
                self._session.cookies, {"BDUSS": self.bduss}
            )
        return self._session

    # -- 签名算法 --
    @staticmethod
    def signature(data: dict) -> str:
        s = "".join(f"{k}={data[k]}" for k in sorted(data))
        return hashlib.md5((s + SIGN_KEY).encode()).hexdigest().upper()

    # -- 带指数退避的请求 --
    def _request(
        self,
        url: str,
        method: str = "get",
        data: Optional[dict] = None,
        retry: int = 3,
    ) -> Optional[dict]:
        for i in range(retry):
            try:
                if method.lower() == "get":
                    resp = self.session.get(url, timeout=10)
                else:
                    resp = self.session.post(url, data=data, timeout=10)

                resp.raise_for_status()
                if not resp.text.strip():
                    raise ValueError("空响应")
                return resp.json()
            except Exception as e:
                if i == retry - 1:
                    logger.error("请求失败，已尝试 %d 次，错误类型为 %s", retry, type(e).__name__)
                    return None
                wait = 1.5 * (2**i) + random.uniform(0, 1)
                logger.warning("请求异常 %s，%.1f 秒后重试 (%d/%d)", type(e).__name__, wait, i + 1, retry)
                time.sleep(wait)
        return None

    # -- 获取 tbs --
    def get_tbs(self) -> Optional[str]:
        """获取 tbs，BDUSS 有效性由后续签到请求自然验证。"""
        result = self._request(TBS_URL)
        if result is None:
            logger.error("获取 tbs 失败")
            return None
        return result.get("tbs", "")

    # -- 获取关注的贴吧列表 --
    def get_favorites(self) -> list[dict]:
        """逐页重试，仅在所有页面均有效时返回完整的关注列表。"""
        forums: list[dict] = []
        seen: set[str] = set()
        page_no = 1

        while True:
            data = {
                "BDUSS": self.bduss,
                "_client_type": "2",
                "_client_id": "wappc_1534235498291_488",
                "_client_version": "9.7.8.0",
                "_phone_imei": "000000000000000",
                "from": "1008621y",
                "page_no": str(page_no),
                "page_size": "200",
                "model": "MI+5",
                "net_type": "1",
                "vcode_tag": "11",
            }
            # 网络异常及业务响应异常共用重试次数，每次重新生成时间戳及签名。
            for attempt in range(len(FAVORITES_RETRY_DELAYS) + 1):
                payload = {**data, "timestamp": str(int(time.time()))}
                payload["sign"] = self.signature(payload)
                result = self._request(LIKE_URL, "post", payload, retry=1)
                try:
                    page, has_more = _parse_favorites_page(result)
                    if all(str(item["id"]) in seen for item in page):
                        raise FavoritesError("分页重复，没有取得新的贴吧")
                    break
                except FavoritesError as exc:
                    if attempt == len(FAVORITES_RETRY_DELAYS):
                        raise FavoritesError(
                            f"第 {page_no} 页获取失败，已尝试 {attempt + 1} 次，原因是{exc}"
                        ) from exc
                    delay = FAVORITES_RETRY_DELAYS[attempt]
                    logger.warning("第 %d 页获取失败，%s，%d 秒后重试", page_no, exc, delay)
                    time.sleep(delay)

            for item in page:
                fid = str(item["id"])
                if fid not in seen:
                    seen.add(fid)
                    forums.append(item)
            if not has_more:
                break

            page_no += 1
            time.sleep(random.uniform(1, 2))

        logger.info(f"共获取到 {len(forums)} 个关注的贴吧")
        return forums

    # -- 单个贴吧签到 --
    def sign_forum(self, fid: str, name: str, tbs: str) -> dict:
        """
        返回 {
            "status": "success" | "exist" | "shield" | "error",
            "rank": Optional[int],   -- 签到排名 (仅 success)
            "message": str,
        }
        """
        data = {**BASE_SIGN_DATA}
        data.update(
            {
                "BDUSS": self.bduss,
                "fid": fid,
                "kw": name,
                "tbs": tbs,
                "timestamp": str(int(time.time())),
            }
        )
        data["sign"] = self.signature(data)

        result = self._request(SIGN_URL, "post", data)
        if result is None:
            return {"status": "error", "rank": None, "message": "网络请求失败"}

        error_code = result.get("error_code", "")
        error_msg = result.get("error_msg", "")

        if error_code == "0":
            rank = None
            if "user_info" in result:
                rank = result["user_info"].get("user_sign_rank")
                rank = int(rank) if rank else None
            return {"status": "success", "rank": rank, "message": "签到成功"}
        elif error_code == "160002":
            return {"status": "exist", "rank": None, "message": error_msg or "今日已签到"}
        elif error_code == "340006":
            return {"status": "shield", "rank": None, "message": "贴吧已被屏蔽"}
        else:
            return {"status": "error", "rank": None, "message": error_msg or "未知错误"}
