import pytest

from giga_agent.modules.telegram_channel.tools import _chat


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("@fn_proxy", "@fn_proxy"),
        ("fn_proxy", "@fn_proxy"),
        ("https://t.me/fn_proxy", "@fn_proxy"),
        ("-1001234567890", -1001234567890),
    ],
)
def test_chat_normalization(raw, expected):
    assert _chat(raw) == expected
