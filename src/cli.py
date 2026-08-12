"""명령줄 공통.

리포트도 지적도 한글이고 문체 규칙이 em대시를 권한다. 그런데 윈도우 콘솔의
기본 코드페이지(한국어 환경이면 cp949)로는 ``—``를 못 찍어서 ``print``가
``UnicodeEncodeError``로 죽는다.

파일로 쓸 때는 ``encoding="utf-8"``을 줘서 괜찮았고, CI는 리눅스라 안 걸렸다.
걸리는 건 **윈도우에서 ``--out`` 없이 돌릴 때**, 그러니까 README가 적어둔
``python -m src.matrix --count 10000`` 그대로다.

터지는 자리가 하필 결과를 찍는 마지막 줄이라, 계산은 다 끝내놓고 출력에서만
죽는다. 그리고 ``contract verify``는 **위반이 있을 때만** 그 줄에 닿으니
초록불일 때는 멀쩡하다가 빨간불이어야 할 때 스택트레이스가 나온다.

글자를 바꿔서 피하지 않는다. 이모지를 지워도 em대시가 남고, em대시를 빼면
문체 규칙과 부딪힌다. 고칠 곳은 글이 아니라 출력 인코딩이다.
"""

from __future__ import annotations

import sys


def utf8_output() -> None:
    """콘솔 코드페이지와 무관하게 UTF-8로 찍는다.

    각 ``main()`` 맨 앞에서 부른다. 불러오는 시점에 자동으로 돌게 하지 않는
    이유는, 시험이나 다른 코드가 이 모듈을 들여오기만 해도 표준 출력이 바뀌는
    건 부작용이기 때문이다.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")
