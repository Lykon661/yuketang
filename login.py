# -*- coding: utf-8 -*-
"""重新登录雨课堂：打开浏览器扫码登录，自动把域名和 cookie 写进 config_local.py。

用法：双击 login.bat，或在项目目录执行  python login.py
想换学校 / 换域名：python login.py --new-domain
"""
import sys

import login_helper
import videoHelper as vh


def main(argv):
    current = "" if "--new-domain" in argv else vh.url_root
    try:
        login_helper.interactive_login(current)
    except login_helper.LoginUnavailable as e:
        print("[登录] 没成功：" + str(e))
        print(vh.MANUAL_LOGIN_HINT)
        return 1
    except KeyboardInterrupt:
        print("\n已取消。")
        return 130
    if not str(vh.study_helper_api_key or "").strip():
        login_helper.prompt_ai_config()
    print("\n完成。可以双击 check.bat 自检，或直接双击 run.bat 开始。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
