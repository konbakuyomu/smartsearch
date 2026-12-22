import asyncio
import json
import time

import httpx
import pytest

from smart_search import cli
from smart_search import service, jev_search


def _reset_config(monkeypatch, tmp_path):
    fake_config_file = tmp_path / "config.json"
    monkeypatch.setattr(service.config, "_config_file", fake_config_file)
    monkeypatch.setattr(service.config, "_cached_model", None)
    for key in [
        "XAI_API_URL",
        "XAI_API_KEY",
        "XAI_MODEL",
        "XAI_TOOLS",
        "XAI_REASONING_EFFORT",
        "OPENAI_COMPATIBLE_API_URL",
        "OPENAI_COMPATIBLE_API_KEY",
        "OPENAI_COMPATIBLE_MODEL",
        "OPENAI_COMPATIBLE_FALLBACK_MODELS",
        "OPENAI_COMPATIBLE_API_MODE",
        "OPENAI_COMPATIBLE_TOOLS",
        "OPENAI_COMPATIBLE_STREAM",
        "SMART_SEARCH_INTENT_ROUTER",
        "SMART_SEARCH_TIMEOUT_SECONDS",
        "INTENT_EMBEDDING_API_URL",
        "INTENT_EMBEDDING_API_KEY",
        "INTENT_EMBEDDING_MODEL",
        "INTENT_EMBEDDING_THRESHOLD",
        "INTENT_EMBEDDING_MARGIN",
        "INTENT_CLASSIFIER_API_URL",
        "INTENT_CLASSIFIER_API_KEY",
        "INTENT_CLASSIFIER_MODEL",
        "INTENT_ROUTER_TIMEOUT_SECONDS",
        "EXA_API_KEY",
        "EXA_BASE_URL",
        "ANYSEARCH_API_KEY",
        "ANYSEARCH_API_URL",
        "ANYSEARCH_TIMEOUT_SECONDS",
        "SCIVERSE_API_TOKEN",
        "SCIVERSE_API_URL",
        "SCIVERSE_TIMEOUT_SECONDS",
        "ZHIPU_API_KEY",
        "ZHIPU_API_URL",
        "ZHIPU_SEARCH_ENGINE",
        "ZHIPU_TIMEOUT_SECONDS",
        "ZHIPU_MCP_API_KEY",
        "ZHIPU_MCP_SEARCH_API_URL",
        "ZHIPU_MCP_READER_API_URL",
        "ZHIPU_MCP_ZREAD_API_URL",
        "ZHIPU_MCP_TIMEOUT_SECONDS",
        "JINA_API_KEY",
        "JINA_READER_API_URL",
        "JINA_RESPOND_WITH",
        "JINA_TIMEOUT_SECONDS",
        "TAVILY_API_KEY",
        "TAVILY_API_URL",
        "FIRECRAWL_API_KEY",
        "FIRECRAWL_API_URL",
    ]:
        monkeypatch.delenv(key, raising=False)
    return fake_config_file


def test_model_set_is_removed_and_current_reports_explicit_models(monkeypatch, tmp_path):
    fake_config_file = _reset_config(monkeypatch, tmp_path)

    service.config_set("XAI_MODEL", "xai-model")
    service.config_set("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    service.config_set("OPENAI_COMPATIBLE_MODEL", "relay-model")

    set_result = service.set_model("legacy-model")
    current_result = service.current_model()

    assert set_result["ok"] is False
    assert set_result["error_type"] == "parameter_error"
    assert "XAI_MODEL" in set_result["error"]
    assert current_result["xai_model"] == "xai-model"
    assert current_result["openai_compatible_model"] == "relay-model"
    assert current_result["config_file"] == str(fake_config_file)


def test_config_set_list_unset_and_path(monkeypatch, tmp_path):
    fake_config_file = _reset_config(monkeypatch, tmp_path)

    set_result = service.config_set("XAI_API_KEY", "xai-test-secret")
    list_result = service.config_list()
    path_result = service.config_path()

    assert set_result["ok"] is True
    assert set_result["value"].startswith("xai-")
    assert "secret" not in json.dumps(list_result)
    assert list_result["values"]["XAI_API_KEY"].startswith("xai-")
    assert path_result["config_file"] == str(fake_config_file)

    unset_result = service.config_unset("XAI_API_KEY")
    assert unset_result["ok"] is True
    assert "XAI_API_KEY" not in service.config_list()["values"]


def test_search_timeout_config_rejects_invalid_persisted_values(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)

    for value in ("0", "-1", "nan", "inf", "not-a-number"):
        result = service.config_set("SMART_SEARCH_TIMEOUT_SECONDS", value)
        assert result["ok"] is False
        assert result["error_type"] == "parameter_error"
        assert "SMART_SEARCH_TIMEOUT_SECONDS" in result["error"]

    assert "SMART_SEARCH_TIMEOUT_SECONDS" not in service.config.get_saved_config(masked=False)


def test_config_file_supplies_explicit_main_settings(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)

    service.config_set("XAI_API_URL", "https://xai.example.com/v1")
    service.config_set("XAI_API_KEY", "xai-config-secret")
    service.config_set("XAI_MODEL", "xai-config-model")
    service.config_set("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    service.config_set("OPENAI_COMPATIBLE_API_KEY", "relay-config-secret")
    service.config_set("OPENAI_COMPATIBLE_MODEL", "relay-config-model")

    assert service.config.xai_api_url == "https://xai.example.com/v1"
    assert service.config.xai_api_key == "xai-config-secret"
    assert service.config.xai_model == "xai-config-model"
    assert service.config.openai_compatible_api_url == "https://relay.example.com/v1"
    assert service.config.openai_compatible_api_key == "relay-config-secret"
    assert service.config.openai_compatible_model == "relay-config-model"


def test_openai_compatible_fallback_models_are_ordered_deduped_and_reported(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)

    service.config_set("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    service.config_set("OPENAI_COMPATIBLE_MODEL", "primary-model")
    service.config_set("OPENAI_COMPATIBLE_FALLBACK_MODELS", "fallback-a, primary-model, fallback-a, fallback-b")

    current_result = service.current_model()

    assert service.config.openai_compatible_fallback_models == ["fallback-a", "fallback-b"]
    assert current_result["openai_compatible_fallback_models"] == ["fallback-a", "fallback-b"]


def test_xai_stream_rejects_values_that_are_not_booleans(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)

    rejected = service.config_set("XAI_STREAM", "on")
    saved = service.config_set("XAI_STREAM", "Yes")

    assert rejected["ok"] is False
    assert "Invalid XAI_STREAM" in rejected["error"]
    assert saved["ok"] is True
    assert service.config.xai_stream is True


def test_current_model_reports_xai_stream(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("XAI_STREAM", "true")

    assert service.current_model()["xai_stream"] is True


def test_openai_compatible_stream_config_defaults_and_boolean_styles(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)

    assert service.config.openai_compatible_stream is False

    for value in ["true", "1", "yes"]:
        monkeypatch.setenv("OPENAI_COMPATIBLE_STREAM", value)
        assert service.config.openai_compatible_stream is True

    monkeypatch.setenv("OPENAI_COMPATIBLE_STREAM", "false")
    assert service.config.openai_compatible_stream is False


def test_openai_compatible_api_mode_defaults_validates_and_reports(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)

    assert service.config.openai_compatible_api_mode == "chat-completions"
    assert service.config_set("OPENAI_COMPATIBLE_API_MODE", "responses")["ok"] is True
    assert service.config.openai_compatible_api_mode == "responses"
    assert service.config.get_config_info()["OPENAI_COMPATIBLE_API_MODE"] == "responses"

    invalid = service.config_set("OPENAI_COMPATIBLE_API_MODE", "legacy-completions")
    assert invalid["ok"] is False
    assert invalid["error_type"] == "parameter_error"
    assert "Invalid OPENAI_COMPATIBLE_API_MODE" in invalid["error"]
    assert service.config.openai_compatible_api_mode == "responses"


def test_openai_compatible_tools_need_responses_mode_on_write_and_read(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    assert service.config.openai_compatible_tools == []

    unknown = service.config_set("OPENAI_COMPATIBLE_TOOLS", "web_search,x_search")
    assert unknown["ok"] is False and unknown["error_type"] == "parameter_error"
    assert "Invalid OPENAI_COMPATIBLE_TOOLS: x_search" in unknown["error"]

    too_early = service.config_set("OPENAI_COMPATIBLE_TOOLS", "web_search")
    assert too_early["ok"] is False and "OPENAI_COMPATIBLE_API_MODE=responses" in too_early["error"]

    assert service.config_set("OPENAI_COMPATIBLE_API_MODE", "responses")["ok"] is True
    assert service.config_set("OPENAI_COMPATIBLE_TOOLS", " Web_Search , web_search ")["ok"] is True
    assert service.config.openai_compatible_tools == ["web_search"]
    assert service.config.get_config_info()["OPENAI_COMPATIBLE_TOOLS"] == "web_search"

    back_to_chat = service.config_set("OPENAI_COMPATIBLE_API_MODE", "chat-completions")
    assert back_to_chat["ok"] is False and "clear OPENAI_COMPATIBLE_TOOLS" in back_to_chat["error"]
    assert service.config.openai_compatible_api_mode == "responses"
    assert service.config_set("OPENAI_COMPATIBLE_TOOLS", "")["ok"] is True
    assert service.config_set("OPENAI_COMPATIBLE_API_MODE", "chat-completions")["ok"] is True


def test_openai_compatible_tools_from_the_environment_are_reported_when_unusable(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_COMPATIBLE_TOOLS", "web_search")

    with pytest.raises(ValueError, match="OPENAI_COMPATIBLE_API_MODE=responses"):
        service.config.openai_compatible_tools
    assert "OPENAI_COMPATIBLE_API_MODE=responses" in service.config.get_config_info()["config_status"]
    model = service.current_model()
    assert model["ok"] is False and model["error_type"] == "parameter_error"


def test_openai_compatible_tools_reach_the_provider_and_fallback_models(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "gpt-6.1-sol")
    monkeypatch.setenv("OPENAI_COMPATIBLE_FALLBACK_MODELS", "gpt-6-astra")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_MODE", "responses")
    monkeypatch.setenv("OPENAI_COMPATIBLE_TOOLS", "web_search")

    configs = service._main_search_provider_configs(providers="openai-compatible")
    candidates = service._openai_model_candidates(configs[0], fallback_mode="auto", model_override="")
    providers = service._main_search_providers(candidates, fallback="auto")

    assert [(item.model, item.tools) for item in providers] == [("gpt-6.1-sol", ["web_search"]), ("gpt-6-astra", ["web_search"])]
    assert service.current_model()["openai_compatible_tools"] == ["web_search"]


@pytest.mark.asyncio
async def test_search_rejects_tools_without_responses_mode_before_a_request(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_COMPATIBLE_TOOLS", "web_search")

    async def should_not_run(self, query, platform="", ctx=None):
        raise AssertionError("provider should not run when its tools can never be sent")

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", should_not_run)
    result = await service.search("what is example", providers="openai-compatible")

    assert result["ok"] is False
    assert result["error_type"] == "parameter_error"
    assert "OPENAI_COMPATIBLE_API_MODE=responses" in result["error"]


def test_web_search_verification_is_off_by_default_and_needs_tools_to_turn_on(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    assert service.config.openai_compatible_require_web_search is False
    assert service.config.get_config_info()["OPENAI_COMPATIBLE_REQUIRE_WEB_SEARCH"] is False

    invalid = service.config_set("OPENAI_COMPATIBLE_REQUIRE_WEB_SEARCH", "sometimes")
    assert invalid["ok"] is False and "Invalid OPENAI_COMPATIBLE_REQUIRE_WEB_SEARCH" in invalid["error"]
    without_tools = service.config_set("OPENAI_COMPATIBLE_REQUIRE_WEB_SEARCH", "true")
    assert without_tools["ok"] is False and without_tools["error_type"] == "parameter_error"
    assert "OPENAI_COMPATIBLE_TOOLS=web_search" in without_tools["error"]
    assert service.config_set("OPENAI_COMPATIBLE_REQUIRE_WEB_SEARCH", "false")["ok"] is True

    batch = service.config.update_config_values({"OPENAI_COMPATIBLE_API_MODE": "responses", "OPENAI_COMPATIBLE_TOOLS": "web_search",
                                                 "OPENAI_COMPATIBLE_REQUIRE_WEB_SEARCH": "true"})
    assert batch["ok"] is True
    assert service.config.openai_compatible_require_web_search is True
    assert service.config.get_config_info()["OPENAI_COMPATIBLE_REQUIRE_WEB_SEARCH"] is True

    # The tools cannot go while verification still depends on them.
    clear_tools = service.config_set("OPENAI_COMPATIBLE_TOOLS", "")
    assert clear_tools["ok"] is False and "OPENAI_COMPATIBLE_REQUIRE_WEB_SEARCH" in clear_tools["error"]
    assert service.config.openai_compatible_tools == ["web_search"]
    assert service.config_set("OPENAI_COMPATIBLE_REQUIRE_WEB_SEARCH", "")["ok"] is True
    assert service.config_set("OPENAI_COMPATIBLE_TOOLS", "")["ok"] is True


@pytest.mark.asyncio
@pytest.mark.parametrize("mode,tools", [("chat-completions", ""), ("responses", "")])
async def test_required_web_search_without_a_web_search_tool_is_a_parameter_error(monkeypatch, tmp_path, mode, tools):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_MODE", mode)
    monkeypatch.setenv("OPENAI_COMPATIBLE_TOOLS", tools)
    monkeypatch.setenv("OPENAI_COMPATIBLE_REQUIRE_WEB_SEARCH", "true")

    async def should_not_run(self, query, platform="", ctx=None):
        raise AssertionError("an unprovable verification must be reported before any request")

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", should_not_run)
    result = await service.search("what is example", providers="openai-compatible")
    assert result["ok"] is False and result["error_type"] == "parameter_error"
    assert "OPENAI_COMPATIBLE_REQUIRE_WEB_SEARCH" in result["error"]
    model = service.current_model()
    assert model["ok"] is False and model["error_type"] == "parameter_error"
    diagnosis = await service.diagnose_openai_compatible()
    assert diagnosis["error_type"] == "parameter_error" and diagnosis["checks"] == []
    assert "OPENAI_COMPATIBLE_REQUIRE_WEB_SEARCH" in service.config.get_config_info()["config_status"]


def test_required_web_search_reaches_the_provider_and_fallback_models(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "gpt-6.1-sol")
    monkeypatch.setenv("OPENAI_COMPATIBLE_FALLBACK_MODELS", "gpt-6-astra")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_MODE", "responses")
    monkeypatch.setenv("OPENAI_COMPATIBLE_TOOLS", "web_search")

    configs = service._main_search_provider_configs(providers="openai-compatible")
    assert configs[0]["require_web_search"] is False
    monkeypatch.setenv("OPENAI_COMPATIBLE_REQUIRE_WEB_SEARCH", "true")
    configs = service._main_search_provider_configs(providers="openai-compatible")
    candidates = service._openai_model_candidates(configs[0], fallback_mode="auto", model_override="")
    providers = service._main_search_providers(candidates, fallback="auto")

    assert [(item.model, item.require_web_search) for item in providers] == [("gpt-6.1-sol", True), ("gpt-6-astra", True)]
    assert service.current_model()["openai_compatible_require_web_search"] is True


def test_current_model_rejects_invalid_openai_compatible_api_mode(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_MODE", "invalid")

    result = service.current_model()

    assert result["ok"] is False
    assert result["error_type"] == "parameter_error"
    assert "Invalid OPENAI_COMPATIBLE_API_MODE" in result["error"]


def test_intent_router_config_defaults_and_saved_values(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)

    assert service.config.intent_router_mode == "jev"
    service.config_set("SMART_SEARCH_INTENT_ROUTER", "rules")
    service.config_set("INTENT_EMBEDDING_API_URL", "https://embed.example.com/v1/embeddings")
    service.config_set("INTENT_EMBEDDING_API_KEY", "embed-secret")
    service.config_set("INTENT_EMBEDDING_MODEL", "embed-model")
    service.config_set("INTENT_EMBEDDING_THRESHOLD", "0.62")
    service.config_set("INTENT_EMBEDDING_MARGIN", "0.08")
    service.config_set("INTENT_CLASSIFIER_API_URL", "https://classifier.example.com/v1/chat/completions")
    service.config_set("INTENT_CLASSIFIER_API_KEY", "classifier-secret")
    service.config_set("INTENT_CLASSIFIER_MODEL", "intent-mini")
    service.config_set("INTENT_ROUTER_TIMEOUT_SECONDS", "3.5")

    assert service.config.intent_router_mode == "local"
    saved = service.config.get_saved_config(masked=False)
    assert saved["INTENT_EMBEDDING_API_KEY"] == "embed-secret"
    assert saved["INTENT_CLASSIFIER_API_KEY"] == "classifier-secret"
    assert saved["INTENT_EMBEDDING_THRESHOLD"] == "0.62"
    assert saved["INTENT_ROUTER_TIMEOUT_SECONDS"] == "3.5"
    assert not service.config.RETIRED_ROUTER_KEYS.intersection(service.config.get_config_info())
    saved = service.config_list()["values"]
    assert saved["INTENT_EMBEDDING_API_KEY"] != "embed-secret"
    assert saved["INTENT_CLASSIFIER_API_KEY"] != "classifier-secret"


def test_retired_embedding_values_do_not_block_active_configuration(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("INTENT_EMBEDDING_THRESHOLD", "1.2")
    monkeypatch.setenv("INTENT_EMBEDDING_MARGIN", "-0.1")
    assert service.config.get_config_info()["config_parameter_errors"] == []
    assert service.intent_router_status()["ok"]


def test_retired_router_timeout_does_not_block_active_configuration(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("INTENT_ROUTER_TIMEOUT_SECONDS", "slow")
    assert service.config.get_config_info()["config_parameter_errors"] == []
    assert service.intent_router_status()["ok"]


def test_router_status_does_not_recommend_retired_presets(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    service.config_set("INTENT_EMBEDDING_MODEL", "Qwen/Qwen3-Embedding-8B")
    status = service.intent_router_status()
    assert status["legacy_remote_routing"] == "retired"
    assert not any(key.startswith("embedding_") for key in status)
    assert service.config.get_saved_config()["INTENT_EMBEDDING_MODEL"] == "Qwen/Qwen3-Embedding-8B"


@pytest.mark.asyncio
async def test_route_calibrate_is_a_non_network_compatibility_error(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    result = await service.route_calibrate(models="good-model,bad-model")
    assert result["deprecated"]
    assert not result["executed_remote"]
    assert result["model_results"] == []


def test_anysearch_config_defaults_and_saved_values(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)

    assert service.config.anysearch_api_url == "https://api.anysearch.com/mcp"
    assert service.config.anysearch_api_key is None
    assert service.config.anysearch_timeout == 30.0

    service.config_set("ANYSEARCH_API_URL", "https://anysearch.example.com/mcp")
    service.config_set("ANYSEARCH_API_KEY", "as-test-secret")
    service.config_set("ANYSEARCH_TIMEOUT_SECONDS", "9")

    assert service.config.anysearch_api_url == "https://anysearch.example.com/mcp"
    assert service.config.anysearch_api_key == "as-test-secret"
    assert service.config.anysearch_timeout == 9.0


def test_sciverse_config_defaults_and_saved_values_are_masked(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)

    assert service.config.sciverse_api_url == "https://api.sciverse.space"
    assert service.config.sciverse_api_token is None
    assert service.config.sciverse_timeout == 30.0

    service.config_set("SCIVERSE_API_URL", "https://sciverse.example.com")
    service.config_set("SCIVERSE_API_TOKEN", "sciverse-test-secret")
    service.config_set("SCIVERSE_TIMEOUT_SECONDS", "9")

    info = service.config_list(show_secrets=False)["values"]

    assert service.config.sciverse_api_url == "https://sciverse.example.com"
    assert service.config.sciverse_api_token == "sciverse-test-secret"
    assert service.config.sciverse_timeout == 9.0
    assert info["SCIVERSE_API_TOKEN"] != "sciverse-test-secret"
    assert info["SCIVERSE_API_TOKEN"].startswith("sciv")


def test_jina_and_zhipu_mcp_config_defaults_and_saved_values(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)

    assert service.config.jina_reader_api_url == "https://r.jina.ai"
    assert service.config.jina_api_key is None
    assert service.config.jina_respond_with == ""
    assert service.config.jina_timeout == 30.0
    assert service.config.zhipu_mcp_search_api_url == "https://open.bigmodel.cn/api/mcp/web_search_prime/mcp"
    assert service.config.zhipu_mcp_reader_api_url == "https://open.bigmodel.cn/api/mcp/web_reader/mcp"
    assert service.config.zhipu_mcp_zread_api_url == "https://open.bigmodel.cn/api/mcp/zread/mcp"

    service.config_set("JINA_API_KEY", "jina-test-secret")
    service.config_set("JINA_READER_API_URL", "https://reader.example.com")
    service.config_set("JINA_RESPOND_WITH", "readerlm-v2")
    service.config_set("JINA_TIMEOUT_SECONDS", "11")
    service.config_set("ZHIPU_MCP_API_KEY", "zmcp-test-secret")
    service.config_set("ZHIPU_MCP_SEARCH_API_URL", "https://zmcp.example.com/search")
    service.config_set("ZHIPU_MCP_READER_API_URL", "https://zmcp.example.com/reader")
    service.config_set("ZHIPU_MCP_ZREAD_API_URL", "https://zmcp.example.com/zread")
    service.config_set("ZHIPU_MCP_TIMEOUT_SECONDS", "12")

    assert service.config.jina_api_key == "jina-test-secret"
    assert service.config.jina_reader_api_url == "https://reader.example.com"
    assert service.config.jina_respond_with == "readerlm-v2"
    assert service.config.jina_timeout == 11.0
    assert service.config.zhipu_mcp_api_key == "zmcp-test-secret"
    assert service.config.zhipu_mcp_search_api_url == "https://zmcp.example.com/search"
    assert service.config.zhipu_mcp_reader_api_url == "https://zmcp.example.com/reader"
    assert service.config.zhipu_mcp_zread_api_url == "https://zmcp.example.com/zread"
    assert service.config.zhipu_mcp_timeout == 12.0


def test_environment_overrides_config_file(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)

    service.config_set("OPENAI_COMPATIBLE_API_URL", "https://config.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://env.example.com/v1")

    assert service.config.openai_compatible_api_url == "https://env.example.com/v1"
    assert service.config.get_config_source("OPENAI_COMPATIBLE_API_URL") == "environment"
    assert service.config.get_config_source("OPENAI_COMPATIBLE_API_KEY") == "default"


def test_config_sources_report_config_file(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)

    service.config_set("XAI_API_KEY", "xai-config-secret")

    sources = service.config.get_config_sources()

    assert sources["XAI_API_KEY"] == "config_file"
    assert sources["XAI_API_URL"] == "default"


def test_deep_research_plan_current_market_is_offline_and_fetch_before_claim(monkeypatch):
    async def should_not_run_provider(*args, **kwargs):
        raise AssertionError("build_deep_research_plan must not call live providers")

    monkeypatch.setattr(service, "search", should_not_run_provider)
    monkeypatch.setattr(service, "fetch", should_not_run_provider)
    monkeypatch.setattr(service, "exa_search", should_not_run_provider)
    monkeypatch.setattr(service, "zhipu_search", should_not_run_provider)

    result = service.build_deep_research_plan(
        "深度搜索一下最近的比特币行情",
        evidence_dir="C:/tmp/smart-search-evidence/test-market",
    )

    assert result["ok"] is True
    assert result["mode"] == "deep_research"
    assert result["query_mode"] == "deep"
    assert result["trigger_source"] == "explicit_cli"
    assert result["intent_signals"]["recency_requirement"] in {"recent", "current"}
    assert result["intent_signals"]["claim_risk"] == "high"
    assert result["evidence_policy"] == "fetch_before_claim"
    assert result["preflight"]["executed_by_deep_command"] is False
    tools = {step["tool"] for step in result["steps"]}
    assert {"search", "fetch"} <= tools
    assert "zhipu-search" in tools
    assert "exa-search" not in tools
    assert tools <= service.DEEP_ALLOWED_TOOLS
    assert all(step["subquestion_id"] for step in result["steps"])


def test_deep_research_default_evidence_dir_uses_platform_temp_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(service.tempfile, "gettempdir", lambda: str(tmp_path))
    result = service.build_deep_research_plan("Deep research default evidence directory")

    expected_root = tmp_path / "smart-search-evidence"
    evidence_dir = result["evidence_dir"]
    evidence_path = service.Path(evidence_dir)

    assert evidence_path.is_absolute()
    assert evidence_path.parent == expected_root
    assert evidence_path.name.endswith("-deep-research-default-evidence-directory")
    for step in result["steps"]:
        assert service.Path(step["output_path"]).parent == evidence_path
        assert step["output_path"] in step["command"]


def test_deep_research_plan_complex_docs_query_has_decomposition():
    result = service.build_deep_research_plan(
        "OpenAI Responses API web_search 和 Chat Completions 联网搜索怎么选",
        budget="deep",
        evidence_dir="C:/tmp/smart-search-evidence/test-openai",
    )

    assert result["difficulty"] == "high"
    assert result["intent_signals"]["docs_api_intent"] is True
    assert len(result["decomposition"]) >= 4
    tools = [step["tool"] for step in result["steps"]]
    assert {"search", "context7-library", "context7-docs", "fetch"} <= set(tools)
    assert "exa-search" not in tools
    assert result["gap_check"]["unsupported_claim_action"] == "downgrade_to_unverified_candidate"


def test_deep_research_plan_docs_official_domain_can_add_exa_after_context7():
    result = service.build_deep_research_plan(
        "React useEffect 官方 API docs",
        budget="deep",
        evidence_dir="C:/tmp/smart-search-evidence/test-react-official",
    )

    tools = [step["tool"] for step in result["steps"]]
    assert {"context7-library", "context7-docs", "exa-search"} <= set(tools)
    assert tools.index("context7-library") < tools.index("exa-search")
    assert tools.index("context7-docs") < tools.index("exa-search")


def test_deep_research_plan_url_first_starts_with_fetch():
    result = service.build_deep_research_plan(
        "https://example.com/source",
        evidence_dir="C:/tmp/smart-search-evidence/test-url",
    )

    assert result["intent_signals"]["known_url"] is True
    assert result["difficulty"] == "standard"
    assert result["steps"][0]["tool"] == "fetch"
    assert "https://example.com/source" in result["steps"][0]["command"]
    assert any(step["tool"] == "exa-similar" for step in result["steps"])


def test_deep_research_claim_verification_does_not_unconditionally_add_exa():
    result = service.build_deep_research_plan(
        "帮我核验这个说法是真是假",
        evidence_dir="C:/tmp/smart-search-evidence/test-claim",
    )

    tools = {step["tool"] for step in result["steps"]}
    assert result["intent_signals"]["cross_validation_need"] == "high"
    assert {"search", "fetch"} <= tools
    assert "exa-search" not in tools


def test_deep_research_quick_budget_keeps_fetch_and_valid_subquestion_links():
    result = service.build_deep_research_plan(
        "OpenAI Responses API web_search 和 Chat Completions 联网搜索怎么选",
        budget="quick",
        evidence_dir="C:/tmp/smart-search-evidence/test-quick",
    )

    subquestion_ids = {item["id"] for item in result["decomposition"]}
    assert len(result["steps"]) <= 4
    assert any(step["tool"] == "fetch" for step in result["steps"])
    assert all(step["subquestion_id"] in subquestion_ids for step in result["steps"])
    for step in result["steps"]:
        assert step["output_path"] in step["command"]


def _configure_research_minimum(monkeypatch):
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://api.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "sk-test-secret")
    monkeypatch.setenv("CONTEXT7_API_KEY", "ctx-secret")
    monkeypatch.setenv("EXA_API_KEY", "exa-secret")
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-secret")
    monkeypatch.setenv("JINA_API_KEY", "jina-secret")


def _research_plan(query: str) -> dict:
    return service.build_deep_research_plan(query, budget="deep", evidence_dir="C:/tmp/smart-search-evidence/test")


@pytest.mark.asyncio
async def test_research_context7_docs_uses_selected_library(monkeypatch, tmp_path):
    monkeypatch.setenv("CONTEXT7_API_KEY", "ctx-test")
    async def libraries(*args, **kwargs):
        return {"ok": True, "results": [
            {"id": "/wrong/library", "title": "Unrelated"},
            {"id": "/reactjs/react.dev", "title": "React"}]}
    async def docs(library_id, query):
        assert library_id == "/reactjs/react.dev"
        return {"ok": True, "content": "React useEffect cleanup docs"}
    monkeypatch.setattr(service, "context7_library", libraries)
    monkeypatch.setattr(service, "context7_docs", docs)
    result = await service.research("React useEffect API docs", budget="standard", evidence_dir=str(tmp_path))
    assert result["ok"]
    assert result["citations"][0]["url"] == "context7:/reactjs/react.dev"
    assert result["degraded"]  # Retrieval succeeded; Jev verification was unavailable.


@pytest.mark.asyncio
async def test_research_keeps_discovery_metadata_for_fetch(monkeypatch, tmp_path):
    monkeypatch.setenv("EXA_API_KEY", "exa-test")
    monkeypatch.setenv("JINA_API_KEY", "jina-test")
    async def exa(*args, **kwargs):
        return {"ok": True, "results": [{"url": "https://react.dev/reference", "title": "React docs"}]}
    async def fetch(url):
        return {"ok": True, "content": "Fetched React API documentation"}
    monkeypatch.setattr(service, "exa_search", exa)
    monkeypatch.setattr(service, "jina_fetch", fetch)
    result = await service.research("React API docs", budget="standard", evidence_dir=str(tmp_path))
    assert result["ok"]
    assert result["discovery_sources"][0]["kind"] == "discovery"
    assert result["citations"] == [{"url": "https://react.dev/reference", "title": "React docs", "provider": "jina"}]
    assert "Fetched React API documentation" in result["content"]


@pytest.mark.asyncio
async def test_docs_search_falls_back_to_exa_when_context7_has_no_eligible_candidate(monkeypatch):
    monkeypatch.setenv("CONTEXT7_API_KEY", "ctx-secret")
    monkeypatch.setenv("EXA_API_KEY", "exa-secret")

    async def fake_context7_library(*args, **kwargs):
        return {
            "ok": True,
            "results": [
                {
                    "id": "/acme/pruner",
                    "title": "Artifact Pruner",
                    "description": "React useEffect documentation and examples.",
                    "trust_score": 100,
                }
            ],
        }

    async def fake_context7_docs(library_id, query):
        assert library_id == "/acme/pruner"
        return {"ok": True, "content": ""}

    async def fake_exa_search(*args, **kwargs):
        return {"ok": True, "results": [{"url": "https://react.dev/reference/react/useEffect", "title": "useEffect"}]}

    monkeypatch.setattr(service, "context7_library", fake_context7_library)
    monkeypatch.setattr(service, "context7_docs", fake_context7_docs)
    monkeypatch.setattr(service, "exa_search", fake_exa_search)

    result = await service.search("React useEffect API docs")
    sources, attempts = result["sources"], result["provider_attempts"]

    assert sources[0]["provider"] == "exa"
    # An unrelated library is a miss for this question, not a Context7 failure.
    assert [(attempt["provider"], attempt["status"]) for attempt in attempts] == [
        ("context7", "empty"),
        ("exa", "ok"),
    ]
    assert attempts[0]["error_type"] == "quality_error"
    assert "provider_health" not in attempts[0]


def test_research_provider_profiles_are_registered_with_capability_boundaries():
    profiles = service.provider_profiles()

    assert profiles["jina"]["capability"] == "web_fetch"
    assert "web_fetch" in profiles["tavily"]["capabilities"]
    assert "web_search" in profiles["firecrawl"]["capabilities"]
    assert profiles["jina"]["fallback_group"] == "web_fetch"
    assert profiles["jina"]["minimum_profile_role"] == "web_fetch_with_key"
    assert "challenge page rejection" in profiles["jina"]["quality_filters"]
    assert "known URL extraction" in profiles["jina"]["route_reasons"]
    assert profiles["anysearch"]["experimental"] is True


def test_provider_descriptions_cover_each_declared_operation_in_both_languages():
    profiles = service.provider_profiles()
    operation_for_capability = {
        "main_search": "search", "docs_search": "search", "web_search": "search",
        "vertical_search": "search", "web_fetch": "fetch", "site_map": "site_map",
        "synthesis": "synthesis",
    }

    for provider, profile in profiles.items():
        capabilities = profile.get("capabilities") or [profile["capability"]]
        operations = {operation_for_capability[capability] for capability in capabilities}
        assert set(profile["descriptions"]) == operations, provider
        for translations in profile["descriptions"].values():
            assert set(translations) == {"en", "zh", "guidance_en", "guidance_zh"}, provider
            assert all(text.strip() for text in translations.values()), provider






def test_research_router_favors_jina_for_known_url_pdf_and_firecrawl_for_dynamic(monkeypatch):
    _configure_research_minimum(monkeypatch)
    monkeypatch.setenv("FIRECRAWL_API_KEY", "firecrawl-secret")

    assert service._research_fetch_order("summarize https://arxiv.org/pdf/2401.00001.pdf")[0] == "jina"
    assert service._research_fetch_order("抓取这个 dynamic javascript cloudflare 页面", "https://example.com/app")[0] == "firecrawl"






def test_research_fallback_detection_is_same_capability_only():
    cross_capability_attempts = [
        service._attempt("docs_search", "context7", "empty", time.time()),
        service._attempt("web_fetch", "jina", "ok", time.time(), result_count=1),
    ]
    same_capability_attempts = [
        service._attempt("web_fetch", "jina", "empty", time.time()),
        service._attempt("web_fetch", "firecrawl", "ok", time.time(), result_count=1),
    ]

    assert service._fallback_used(cross_capability_attempts) is False
    assert service._fallback_used(same_capability_attempts) is True


@pytest.mark.asyncio
async def test_research_executes_evidence_only_workflow(monkeypatch, tmp_path):
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test")
    async def discover(*args, **kwargs):
        return [{"url": "https://evidence.example.com/source", "content": "Discovery snippet"}]
    async def fetch(url):
        return "Fetched body only."
    monkeypatch.setattr(service, "call_tavily_search", discover)
    monkeypatch.setattr(service, "call_tavily_extract", fetch)
    result = await service.research("Find evidence", budget="standard", evidence_dir=str(tmp_path))
    assert result["ok"]
    assert result["query_mode"] == "research"
    assert result["route_policy_version"] == "jev-v2"
    assert "Fetched body only" in result["final_answer"]
    assert "Discovery snippet" not in result["final_answer"]
    assert (tmp_path / "summary.json").exists()


@pytest.mark.asyncio
async def test_research_reports_gaps_without_citing_discovery(monkeypatch, tmp_path):
    monkeypatch.setenv("EXA_API_KEY", "exa-test")
    async def discover(*args, **kwargs):
        return {"ok": True, "results": [{"url": "https://candidate.example.com", "content": "Snippet"}]}
    monkeypatch.setattr(service, "exa_search", discover)
    result = await service.research("Find sources", evidence_dir=str(tmp_path))
    assert not result["ok"]
    assert result["degraded"]
    assert result["discovery_sources"]
    assert result["citations"] == []
    assert result["evidence_items"] == []
    assert result["gap_check"]["status"] == "failed"


@pytest.mark.asyncio
async def test_research_fallback_off_limits_same_capability_fetch(monkeypatch, tmp_path):
    monkeypatch.setenv("SMART_SEARCH_INTENT_ROUTER", "local")
    monkeypatch.setenv("JINA_API_KEY", "jina-test")
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test")
    async def empty(url):
        return {"ok": True, "content": ""}
    async def forbidden(*args, **kwargs):
        raise AssertionError("fallback is disabled")
    monkeypatch.setattr(service, "jina_fetch", empty)
    monkeypatch.setattr(service, "call_tavily_extract", forbidden)
    monkeypatch.setattr(service, "call_tavily_search", forbidden)
    result = await service.research("https://example.com/source", budget="quick", evidence_dir=str(tmp_path), fallback="off")
    assert not result["ok"]
    assert [a["provider"] for a in result["provider_attempts"]] == ["jina"]
    assert not result["fallback_used"]


@pytest.mark.asyncio
async def test_research_fallback_off_can_read_the_discovered_source(monkeypatch, tmp_path):
    monkeypatch.setenv("SMART_SEARCH_INTENT_ROUTER", "local")
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test")
    async def discover(*args, **kwargs):
        return [{"url": "https://official.example.com", "content": "Snippet"}]
    async def fetch(url):
        return "Official body"
    monkeypatch.setattr(service, "call_tavily_search", discover)
    monkeypatch.setattr(service, "call_tavily_extract", fetch)
    result = await service.research("Find evidence", budget="quick", evidence_dir=str(tmp_path), fallback="off")
    assert result["ok"]
    assert [a["operation"] for a in result["provider_attempts"]] == ["search", "fetch"]
    assert len(result["citations"]) == 1


def test_legacy_main_search_config_keys_are_rejected(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)

    for key in [
        "SMART_SEARCH_API_URL",
        "SMART_SEARCH_API_KEY",
        "SMART_SEARCH_API_MODE",
        "SMART_SEARCH_MODEL",
        "SMART_SEARCH_XAI_TOOLS",
    ]:
        result = service.config_set(key, "legacy")
        assert result["ok"] is False
        assert result["error_type"] == "parameter_error"
        assert f"Unsupported config key: {key}" in result["error"]


def test_legacy_main_search_config_keys_are_ignored_from_saved_config(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)

    service.config._save_config_file(
        {
            "SMART_SEARCH_API_URL": "https://legacy.example.com/v1",
            "SMART_SEARCH_API_KEY": "legacy-secret",
            "XAI_API_KEY": "xai-config-secret",
        }
    )

    saved = service.config_list()["values"]

    assert "SMART_SEARCH_API_URL" not in saved
    assert "SMART_SEARCH_API_KEY" not in saved
    assert saved["XAI_API_KEY"].startswith("xai-")


@pytest.mark.parametrize("value", ["none", "low", "Medium", " HIGH ", "XHigh"])
def test_xai_reasoning_effort_validation(monkeypatch, tmp_path, value):
    config_file = _reset_config(monkeypatch, tmp_path)
    assert service.config.xai_reasoning_effort == ""

    saved = service.config_set("XAI_REASONING_EFFORT", value)

    assert saved["ok"] is True
    assert saved["value"] == value.strip().lower()
    assert json.loads(config_file.read_text(encoding="utf-8"))["XAI_REASONING_EFFORT"] == value.strip().lower()
    assert service.config.xai_reasoning_effort == value.strip().lower()

    rejected = service.config_set("XAI_REASONING_EFFORT", "ultra")

    assert rejected["ok"] is False
    assert rejected["error_type"] == "parameter_error"
    assert "Invalid XAI_REASONING_EFFORT" in rejected["error"]
    assert service.config.xai_reasoning_effort == value.strip().lower()
    assert service.config_set("XAI_REASONING_EFFORT", "")["ok"] is True
    assert service.config.xai_reasoning_effort == ""


@pytest.mark.parametrize("value", ["ultra", " ULTRA "])
def test_invalid_xai_reasoning_effort_is_reported_not_raised(monkeypatch, tmp_path, value):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("XAI_REASONING_EFFORT", value)

    info = service.config.get_config_info()

    assert info["XAI_REASONING_EFFORT"] == value
    assert any("XAI_REASONING_EFFORT" in error for error in info["config_parameter_errors"])
    assert info["config_status"].startswith("config_error")


def test_xai_tools_validation(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)

    service.config_set("XAI_TOOLS", "web_search,x_search,web_search")
    assert service.config.parse_xai_tools() == ["web_search", "x_search"]

    rejected = service.config_set("XAI_TOOLS", "web_search,bad_tool")
    assert rejected["ok"] is False
    assert "Invalid XAI_TOOLS" in rejected["error"]
    assert service.config.parse_xai_tools() == ["web_search", "x_search"]


@pytest.mark.asyncio
async def test_zhipu_search_uses_configured_engine_and_command_override(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    service.config_set("ZHIPU_API_KEY", "zhipu-test-secret")
    service.config_set("ZHIPU_API_URL", "https://zhipu.example.com/api")
    service.config_set("ZHIPU_SEARCH_ENGINE", "search_pro")
    calls = []

    class FakeZhipuProvider:
        def __init__(self, api_url, api_key, search_engine, timeout):
            self.api_url = api_url
            self.api_key = api_key
            self.search_engine = search_engine
            self.timeout = timeout
            calls.append({"init_engine": search_engine, "api_url": api_url})

        async def search(self, **kwargs):
            calls[-1]["call_engine"] = kwargs.get("search_engine")
            engine = kwargs.get("search_engine") or self.search_engine
            return json.dumps({"ok": True, "search_engine": engine, "results": [], "elapsed_ms": 1})

    monkeypatch.setattr(service, "ZhipuWebSearchProvider", FakeZhipuProvider)

    configured_result = await service.zhipu_search("test")
    override_result = await service.zhipu_search("test", search_engine="search_pro_quark")

    assert configured_result["search_engine"] == "search_pro"
    assert override_result["search_engine"] == "search_pro_quark"
    assert calls == [
        {"init_engine": "search_pro", "api_url": "https://zhipu.example.com/api", "call_engine": None},
        {"init_engine": "search_pro_quark", "api_url": "https://zhipu.example.com/api", "call_engine": "search_pro_quark"},
    ]


@pytest.mark.asyncio
async def test_search_returns_sources(monkeypatch):
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://api.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "sk-test-secret")

    async def fake_search(self, query, platform="", ctx=None):
        return 'Answer.\n\nsources([{"url":"https://example.com","title":"Example"}])'

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fake_search)
    monkeypatch.setattr(service, "call_tavily_search", lambda *a, **k: None)
    monkeypatch.setattr(service, "call_firecrawl_search", lambda *a, **k: None)

    result = await service.search("what is example")

    assert result["ok"] is True
    assert result["primary_api_mode"] == "chat-completions"
    assert result["content"] == "Answer."
    assert result["sources_count"] == 1
    assert result["primary_sources_count"] == 1
    assert result["extra_sources_count"] == 0
    assert result["sources"][0]["url"] == "https://example.com"
    assert result["primary_sources"][0]["url"] == "https://example.com"
    assert result["extra_sources"] == []
    assert result["source_warning"] == ""


@pytest.mark.asyncio
async def test_extra_sources_limits_results_without_an_extra_channel(monkeypatch):
    monkeypatch.setenv("EXA_API_KEY", "exa-test")
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test")
    counts = []
    async def exa(query, num_results=5, **kwargs):
        counts.append(num_results)
        return {"ok": True, "results": [{"url": "https://example.com", "content": "Source text"}]}
    async def forbidden(*args, **kwargs):
        raise AssertionError("no extra channel after successful ordinary search")
    monkeypatch.setattr(service, "exa_search", exa)
    monkeypatch.setattr(service, "call_tavily_search", forbidden)
    result = await service.search("API docs", extra_sources=2)
    assert result["ok"]
    assert counts == [2]
    assert result["extra_sources"] == []
    assert len(result["provider_attempts"]) == 1


@pytest.mark.asyncio
async def test_search_uses_xai_responses_for_explicit_xai_config(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test-secret")
    captured = {}

    async def fake_search(self, query, platform="", ctx=None):
        captured["provider"] = self.__class__.__name__
        captured["tools"] = self.tools
        return "Answer [[1]](https://example.com)."

    monkeypatch.setattr(service.XAIResponsesSearchProvider, "search", fake_search)
    monkeypatch.setattr(service, "call_tavily_search", lambda *a, **k: None)
    monkeypatch.setattr(service, "call_firecrawl_search", lambda *a, **k: None)

    result = await service.search("what is example")

    assert result["ok"] is True
    assert result["primary_api_mode"] == "xai-responses"
    assert captured["provider"] == "XAIResponsesSearchProvider"
    assert captured["tools"] == ["web_search", "x_search"]
    assert result["sources"][0]["url"] == "https://example.com"


@pytest.mark.asyncio
async def test_xai_inline_sources_flow_to_primary_source_rendering(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("SMART_SEARCH_MINIMUM_PROFILE", "off")
    monkeypatch.setenv("XAI_API_KEY", "xai-test-secret")

    class InlineResponse:
        def json(self):
            return {
                "output": [
                    {
                        "content": [
                            {
                                "type": "output_text",
                                "text": (
                                    "Read [the docs](https://docs.example.com/guide), then "
                                    "https://news.example.com/latest."
                                ),
                                "annotations": [],
                            }
                        ]
                    }
                ]
            }

    async def fake_search(self, query, platform="", ctx=None):
        return await self._parse_response(InlineResponse())

    monkeypatch.setattr(service.XAIResponsesSearchProvider, "search", fake_search)

    result = await service.search("what is new")
    rendered = cli._format_markdown("search", result)

    assert result["content"] == (
        "Read [the docs](https://docs.example.com/guide), then "
        "https://news.example.com/latest."
    )
    assert [item["url"] for item in result["primary_sources"]] == [
        "https://docs.example.com/guide", "https://news.example.com/latest",
    ]
    assert result["sources"] == result["primary_sources"]
    assert "## Primary Sources" in rendered
    assert "- [https://docs.example.com/guide](https://docs.example.com/guide)" in rendered
    assert "- [https://news.example.com/latest](https://news.example.com/latest)" in rendered
    assert rendered.index("https://docs.example.com/guide") < rendered.index("https://news.example.com/latest")


@pytest.mark.asyncio
async def test_search_fallbacks_from_xai_responses_to_openai_compatible(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test-secret")
    monkeypatch.setenv("XAI_MODEL", "xai-model")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "relay-model")
    captured = []

    async def failing_xai(self, query, platform="", ctx=None):
        captured.append((self.__class__.__name__, self.api_url, self.api_key, self.model))
        request = httpx.Request("POST", "https://api.x.ai/v1/responses")
        response = httpx.Response(503, text="responses unavailable", request=request)
        raise httpx.HTTPStatusError("responses unavailable", request=request, response=response)

    async def fallback_openai(self, query, platform="", ctx=None):
        captured.append((self.__class__.__name__, self.api_url, self.api_key, self.model))
        return 'Fallback answer.\n\nsources([{"url":"https://fallback.example.com","title":"Fallback"}])'

    monkeypatch.setattr(service.XAIResponsesSearchProvider, "search", failing_xai)
    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fallback_openai)

    result = await service.search("what is example")

    assert result["ok"] is True
    assert result["content"] == "Fallback answer."
    assert result["fallback_used"] is True
    assert [a["provider"] for a in result["provider_attempts"][:2]] == ["xai-responses", "openai-compatible"]
    assert [a["model"] for a in result["provider_attempts"][:2]] == ["xai-model", "relay-model"]
    assert result["provider"] == "openai-compatible"
    assert result["provider_attempts"][0]["status"] == "error"
    assert result["provider_attempts"][1]["status"] == "ok"
    assert result["primary_api_mode"] == "chat-completions"
    assert result["model"] == "relay-model"
    assert result["routing_decision"]["main_search_chain"] == ["xai-responses", "openai-compatible"]
    assert captured == [
        ("XAIResponsesSearchProvider", "https://api.x.ai/v1", "xai-test-secret", "xai-model"),
        ("OpenAICompatibleSearchProvider", "https://relay.example.com/v1", "relay-test-secret", "relay-model"),
    ]


@pytest.mark.asyncio
async def test_search_does_not_fake_openai_compatible_fallback_when_only_xai_configured(monkeypatch):
    monkeypatch.setenv("SMART_SEARCH_INTENT_ROUTER", "local")
    monkeypatch.setenv("XAI_API_KEY", "xai-test-secret")

    async def failing_xai(self, query, platform="", ctx=None):
        request = httpx.Request("POST", "https://api.x.ai/v1/responses")
        response = httpx.Response(503, text="responses unavailable", request=request)
        raise httpx.HTTPStatusError("responses unavailable", request=request, response=response)

    async def should_not_run(self, query, platform="", ctx=None):
        raise AssertionError("OpenAI-compatible fallback requires its own configured URL and key")

    monkeypatch.setattr(service.XAIResponsesSearchProvider, "search", failing_xai)
    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", should_not_run)

    result = await service.search("what is example")

    assert result["ok"] is False
    assert result["fallback_used"] is False
    assert [a["provider"] for a in result["provider_attempts"]] == ["xai-responses"]


@pytest.mark.asyncio
async def test_search_accepts_only_openai_compatible_as_main_provider(monkeypatch):
    monkeypatch.setenv("SMART_SEARCH_MINIMUM_PROFILE", "standard")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("EXA_API_KEY", "exa-test-secret")
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test-secret")

    async def fake_search(self, query, platform="", ctx=None):
        return "Relay answer. https://example.com/source"

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fake_search)

    result = await service.search("what is example")

    assert result["ok"] is True
    assert result["primary_api_mode"] == "chat-completions"
    assert result["routing_decision"]["main_search_chain"] == ["openai-compatible"]
    assert result["capability_status"]["main_search"]["configured"] == ["openai-compatible"]


@pytest.mark.asyncio
async def test_search_passes_openai_compatible_responses_mode_and_mode_telemetry(monkeypatch):
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_MODE", "responses")
    captured = {}

    async def fake_search(self, query, platform="", ctx=None):
        captured["api_mode"] = self.api_mode
        captured["endpoint"] = self._api_endpoint()
        return "Relay answer. https://example.com/source"

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fake_search)

    result = await service.search("what is example", providers="openai-compatible")

    assert result["ok"] is True
    assert result["primary_api_mode"] == "responses"
    assert captured == {"api_mode": "responses", "endpoint": "https://relay.example.com/v1/responses"}
    assert result["routing_decision"]["openai_compatible_api_mode"] == "responses"
    assert result["provider_attempts"][0]["api_mode"] == "responses"
    assert result["provider_attempts"][0]["endpoint"] == "https://relay.example.com/v1/responses"


@pytest.mark.asyncio
async def test_search_rejects_invalid_openai_compatible_mode_before_provider_work(monkeypatch):
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_MODE", "not-a-mode")

    async def should_not_run(self, query, platform="", ctx=None):
        raise AssertionError("provider should not run for an invalid API mode")

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", should_not_run)

    result = await service.search("what is example", providers="openai-compatible")

    assert result["ok"] is False
    assert result["error_type"] == "parameter_error"
    assert "Invalid OPENAI_COMPATIBLE_API_MODE" in result["error"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("config_stream", "override_stream", "expected_stream"),
    [
        ("true", None, True),
        ("false", True, True),
        ("true", False, False),
    ],
)
async def test_search_passes_openai_compatible_stream_config_and_cli_override(monkeypatch, config_stream, override_stream, expected_stream):
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_STREAM", config_stream)
    captured = {}

    async def fake_search(self, query, platform="", ctx=None):
        captured["stream"] = self.stream
        return "Relay answer. https://example.com/source"

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fake_search)

    kwargs = {} if override_stream is None else {"stream": override_stream}
    result = await service.search("what is example", **kwargs)

    assert result["ok"] is True
    assert captured["stream"] is expected_stream
    assert result["routing_decision"]["openai_compatible_stream"] is expected_stream


@pytest.mark.asyncio
async def test_search_openai_compatible_primary_model_falls_back_to_configured_model(monkeypatch):
    service.reset_runtime_breakers()
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "primary-model")
    monkeypatch.setenv("OPENAI_COMPATIBLE_FALLBACK_MODELS", "fallback-model")
    seen_models = []

    async def fake_search(self, query, platform="", ctx=None):
        seen_models.append(self.model)
        self.last_transport_attempts = [
            {
                "transport": "non_stream",
                "status": "empty" if self.model == "primary-model" else "ok",
                "error_type": "network_error" if self.model == "primary-model" else "",
                "error": "empty" if self.model == "primary-model" else "",
                "elapsed_ms": 1,
                "result_count": 0 if self.model == "primary-model" else 1,
                "model": self.model,
            }
        ]
        if self.model == "primary-model":
            return ""
        return "Fallback answer. https://example.com/source"

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fake_search)

    result = await service.search("what is example", providers="openai-compatible")

    assert result["ok"] is True
    assert result["model"] == "fallback-model"
    assert result["model_fallback_used"] is True
    assert result["fallback_used"] is True
    assert seen_models == ["primary-model", "fallback-model"]
    assert result["routing_decision"]["openai_compatible_models"] == ["primary-model", "fallback-model"]
    assert any(attempt.get("fallback_from_model") == "primary-model" for attempt in result["provider_attempts"])


@pytest.mark.asyncio
async def test_search_model_override_disables_configured_fallback_models(monkeypatch):
    service.reset_runtime_breakers()
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "primary-model")
    monkeypatch.setenv("OPENAI_COMPATIBLE_FALLBACK_MODELS", "fallback-model")
    seen_models = []

    async def fake_search(self, query, platform="", ctx=None):
        seen_models.append(self.model)
        return ""

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fake_search)

    result = await service.search("what is example", providers="openai-compatible", model="override-model")

    assert result["ok"] is False
    assert result["model_fallback_used"] is False
    assert seen_models == ["override-model"]
    assert result["routing_decision"]["openai_compatible_models"] == ["override-model"]


@pytest.mark.asyncio
async def test_search_fallback_off_disables_model_fallback_but_keeps_transport_attempts(monkeypatch):
    monkeypatch.setenv("SMART_SEARCH_INTENT_ROUTER", "local")
    service.reset_runtime_breakers()
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "primary-model")
    monkeypatch.setenv("OPENAI_COMPATIBLE_FALLBACK_MODELS", "fallback-model")
    monkeypatch.setenv("OPENAI_COMPATIBLE_STREAM", "true")
    seen_models = []

    async def fake_search(self, query, platform="", ctx=None):
        seen_models.append(self.model)
        self.last_transport_attempts = [
            {
                "transport": "stream",
                "status": "empty",
                "error_type": "network_error",
                "error": "empty stream",
                "elapsed_ms": 1,
                "result_count": 0,
                "model": self.model,
            },
            {
                "transport": "non_stream",
                "status": "ok",
                "error_type": "",
                "error": "",
                "elapsed_ms": 1,
                "result_count": 1,
                "model": self.model,
                "fallback_from_transport": "stream",
            },
        ]
        return "Rescued answer. https://example.com/source"

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fake_search)

    result = await service.search("what is example", providers="openai-compatible", fallback="off")

    assert result["ok"] is True
    assert seen_models == ["primary-model"]
    assert result["transport_fallback_used"] is True
    assert result["model_fallback_used"] is False
    assert result["fallback_used"] is True
    assert result["routing_decision"]["openai_compatible_model_fallback_enabled"] is False


@pytest.mark.asyncio
async def test_search_model_breaker_skips_primary_model(monkeypatch):
    service.reset_runtime_breakers()
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "primary-model")
    monkeypatch.setenv("OPENAI_COMPATIBLE_FALLBACK_MODELS", "fallback-model")
    service._record_openai_model_failure("https://relay.example.com/v1", "primary-model")
    service._record_openai_model_failure("https://relay.example.com/v1", "primary-model")
    seen_models = []

    async def fake_search(self, query, platform="", ctx=None):
        seen_models.append(self.model)
        return "Fallback answer. https://example.com/source"

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fake_search)

    result = await service.search("what is example", providers="openai-compatible")

    assert result["ok"] is True
    assert seen_models == ["fallback-model"]
    assert result["model"] == "fallback-model"
    assert result["model_fallback_used"] is True
    assert result["provider_attempts"][0]["status"] == "skipped"
    assert result["provider_attempts"][0]["breaker_state"]["state"] == "open"


def test_openai_model_breakers_are_isolated_by_api_mode():
    service.reset_runtime_breakers()
    api_url = "https://relay.example.com/v1"
    model = "primary-model"

    service._record_openai_model_failure(api_url, model, "chat-completions")
    service._record_openai_model_failure(api_url, model, "chat-completions")

    assert service._openai_model_breaker_state(api_url, model, "chat-completions")["state"] == "open"
    assert service._openai_model_breaker_state(api_url, model, "responses")["state"] == "closed"


def test_attempt_timeout_uses_remaining_budget_even_with_multiple_candidates():
    start = time.monotonic()

    timeout = service._attempt_timeout_seconds(start, 90.0, remaining_candidates=2)

    assert timeout is not None
    assert 89.0 <= timeout <= 90.0


def test_openai_fallback_model_inventory_warns_for_unknown_models():
    inventory = service._openai_fallback_model_inventory(
        ["missing-model", "grok-4.6"],
        ["grok-4.6", "grok-4.5"],
        primary_model="grok-4.6",
    )

    assert inventory["status"] == "warning"
    assert inventory["unknown_fallback_models"] == ["missing-model"]
    assert inventory["known_fallback_models"] == ["grok-4.6"]
    assert inventory["timeout_policy"] == "remaining_budget"


def test_openai_fallback_model_inventory_skips_without_model_list():
    inventory = service._openai_fallback_model_inventory(["fallback-model"], [])

    assert inventory["status"] == "skipped"
    assert inventory["unknown_fallback_models"] == []


@pytest.mark.asyncio
async def test_search_does_not_cap_primary_timeout_when_fallback_configured(monkeypatch):
    service.reset_runtime_breakers()
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "primary-model")
    monkeypatch.setenv("OPENAI_COMPATIBLE_FALLBACK_MODELS", "fallback-model")
    seen_timeouts = []

    async def fake_search(self, query, platform="", ctx=None):
        return "Primary answer with https://example.com/source"

    async def fake_wait_for(coro, timeout=None):
        seen_timeouts.append(timeout)
        return await coro

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fake_search)
    monkeypatch.setattr(service.asyncio, "wait_for", fake_wait_for)

    result = await service.search("what is example", providers="openai-compatible", timeout_seconds=90)

    assert result["ok"] is True
    assert result["model"] == "primary-model"
    assert result["model_fallback_used"] is False
    assert result["routing_decision"]["openai_compatible_timeout_policy"] == "remaining_budget"
    assert seen_timeouts
    assert seen_timeouts[0] >= 80
    assert any(attempt.get("attempt_timeout_seconds", 0) >= 80 for attempt in result["provider_attempts"])


@pytest.mark.asyncio
async def test_search_gives_fallback_remaining_budget_after_primary_hard_failure(monkeypatch):
    service.reset_runtime_breakers()
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "primary-model")
    monkeypatch.setenv("OPENAI_COMPATIBLE_FALLBACK_MODELS", "fallback-model")
    seen_timeouts = []

    async def fake_search(self, query, platform="", ctx=None):
        if self.model == "primary-model":
            raise httpx.HTTPStatusError(
                "missing",
                request=httpx.Request("POST", "https://relay.example.com/v1/chat/completions"),
                response=httpx.Response(503, json={"error": {"code": "model_not_found"}}, request=httpx.Request("POST", "https://relay.example.com/v1/chat/completions")),
            )
        return "Fallback answer with https://example.com/source"

    async def fake_wait_for(coro, timeout=None):
        seen_timeouts.append(timeout)
        return await coro

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fake_search)
    monkeypatch.setattr(service.asyncio, "wait_for", fake_wait_for)

    result = await service.search("what is example", providers="openai-compatible", timeout_seconds=90)

    assert result["ok"] is True
    assert result["model"] == "fallback-model"
    assert result["model_fallback_used"] is True
    assert len(result["provider_attempts"]) == 2
    assert all(a["attempt_timeout_seconds"] >= 80 for a in result["provider_attempts"])


@pytest.mark.asyncio
async def test_diagnose_reports_unknown_fallback_models_without_failing_ok(monkeypatch):
    async def fake_web(*args, **kwargs):
        return {"name": "联网搜索能力", "status": "ok", "message": "返回 1 个来源", "has_content": True}

    monkeypatch.setattr(service, "_probe_openai_compatible_web_search", fake_web)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "grok-4.6")
    monkeypatch.setenv("OPENAI_COMPATIBLE_FALLBACK_MODELS", "missing-model")

    async def fake_quick(api_url, api_key, model):
        return {"status": "ok", "message": "chat ok", "response_time_ms": 10, "http_status": 200, "content_type": "application/json", "has_content": True}

    async def fake_probe(api_url, api_key, model, *, stream, timeout_seconds):
        return {
            "name": "真实 search 请求 (stream=true)" if stream else "真实 search 请求 (stream=false)",
            "status": "ok",
            "message": "ok",
            "response_time_ms": 10,
            "http_status": 200,
            "content_type": "application/json",
            "has_content": True,
            "stream": stream,
        }

    async def fake_models(api_url, api_key):
        return ["grok-4.6", "grok-4.5"]

    monkeypatch.setattr(service, "_test_primary_chat_completion", fake_quick)
    monkeypatch.setattr(service, "_probe_openai_compatible_search_shape", fake_probe)
    monkeypatch.setattr(service, "fetch_available_models", fake_models)

    result = await service.diagnose_openai_compatible(timeout_seconds=5)

    assert result["ok"] is True
    assert result["timeout_policy"] == "remaining_budget"
    assert result["fallback_model_inventory"]["unknown_fallback_models"] == ["missing-model"]
    assert any(check.get("name") == "兜底模型清单" and check.get("status") == "warning" for check in result["checks"])
    assert "不在上游" in result["recommendation"]


@pytest.mark.asyncio
async def test_doctor_warns_unknown_fallback_models_without_failing_ok(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "grok-4.6")
    monkeypatch.setenv("OPENAI_COMPATIBLE_FALLBACK_MODELS", "missing-model")
    monkeypatch.setenv("EXA_API_KEY", "exa-test-secret")
    monkeypatch.setenv("CONTEXT7_API_KEY", "ctx-test-secret")
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test-secret")

    async def fake_main(provider_config):
        return {
            "status": "ok",
            "message": "ok",
            "available_models": ["grok-4.6"],
            "models_endpoint_test": {"status": "ok", "available_models": ["grok-4.6"]},
            "chat_completion_test": {"status": "ok"},
        }

    async def fake_ok():
        return {"status": "ok", "message": "ok"}

    monkeypatch.setattr(service, "_safe_test_main_provider_connection", fake_main)
    monkeypatch.setattr(service, "_test_exa_connection", fake_ok)
    monkeypatch.setattr(service, "_test_tavily_connection", fake_ok)
    monkeypatch.setattr(service, "_test_jina_connection", fake_ok)
    monkeypatch.setattr(service, "_test_zhipu_connection", fake_ok)
    monkeypatch.setattr(service, "_test_zhipu_mcp_connection", fake_ok)
    monkeypatch.setattr(service, "_test_context7_connection", fake_ok)

    result = await service.doctor()

    assert result["ok"] is True
    assert result["openai_compatible_fallback_inventory"]["status"] == "warning"
    assert result["openai_compatible_fallback_inventory"]["unknown_fallback_models"] == ["missing-model"]


def test_anysearch_vertical_status_is_experimental_and_not_minimum_required(monkeypatch):
    monkeypatch.setenv("SMART_SEARCH_MINIMUM_PROFILE", "standard")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("EXA_API_KEY", "exa-test-secret")
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test-secret")
    monkeypatch.delenv("ANYSEARCH_API_KEY", raising=False)

    without_anysearch = service.validate_minimum_profile()
    assert without_anysearch["ok"] is True
    assert without_anysearch["capability_status"]["vertical_search"]["configured"] == []
    assert without_anysearch["capability_status"]["vertical_search"]["experimental"] is True

    monkeypatch.setenv("ANYSEARCH_API_KEY", "as-test-secret")
    with_anysearch = service.validate_minimum_profile()
    assert with_anysearch["ok"] is True
    assert with_anysearch["missing"] == []
    assert with_anysearch["required"] == ["retrieval"]
    assert with_anysearch["capability_status"]["vertical_search"]["configured"] == ["anysearch"]


def test_sciverse_vertical_status_is_explicit_only_and_not_default_route(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("SMART_SEARCH_MINIMUM_PROFILE", "standard")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("EXA_API_KEY", "exa-test-secret")
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test-secret")
    monkeypatch.setenv("SCIVERSE_API_TOKEN", "sciverse-test-secret")
    monkeypatch.delenv("ANYSEARCH_API_KEY", raising=False)

    result = service.validate_minimum_profile()
    channels = jev_search.available_channels(service, "CVE structured vertical search", [])

    assert result["ok"] is True
    assert result["required"] == ["retrieval"]
    vertical_status = result["capability_status"]["vertical_search"]
    assert vertical_status["configured"] == ["sciverse"]
    assert vertical_status["explicit_only"] == ["sciverse"]
    assert vertical_status["route_enabled"]["sciverse"] is False
    assert all(item["provider"] != "sciverse" for item in channels)


def test_jina_key_satisfies_web_fetch_but_anonymous_jina_does_not(monkeypatch):
    monkeypatch.setenv("SMART_SEARCH_MINIMUM_PROFILE", "standard")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("EXA_API_KEY", "exa-test-secret")
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.delenv("FIRECRAWL_API_KEY", raising=False)
    monkeypatch.delenv("JINA_API_KEY", raising=False)
    monkeypatch.setenv("JINA_READER_API_URL", "https://r.jina.ai")

    without_key = service.validate_minimum_profile()
    assert without_key["ok"] is True
    assert without_key["missing"] == []
    assert "jina" not in without_key["capability_status"]["web_fetch"]["configured"]

    monkeypatch.setenv("JINA_API_KEY", "jina-test-secret")
    with_key = service.validate_minimum_profile()
    assert with_key["ok"] is True
    assert with_key["missing"] == []
    assert with_key["capability_status"]["web_fetch"]["configured"] == ["jina"]


def test_zhipu_mcp_key_satisfies_web_search_and_reader_fetch_as_separate_provider(monkeypatch):
    monkeypatch.setenv("SMART_SEARCH_MINIMUM_PROFILE", "standard")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("EXA_API_KEY", "exa-test-secret")
    monkeypatch.setenv("ZHIPU_MCP_API_KEY", "zmcp-test-secret")
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.delenv("FIRECRAWL_API_KEY", raising=False)

    result = service.validate_minimum_profile()

    assert result["ok"] is True
    assert result["missing"] == []
    assert result["capability_status"]["web_search"]["configured"] == ["zhipu-mcp"]
    assert result["capability_status"]["web_search"]["fallback_chain"] == ["zhipu", "zhipu-mcp", "tavily", "firecrawl", "tinyfish", "deepseek", "yuanbao", "specstream", "searchapi"]
    assert result["capability_status"]["web_fetch"]["configured"] == ["zhipu-mcp-reader"]


@pytest.mark.asyncio
async def test_zhipu_mcp_web_search_error_records_attempt_and_falls_back_same_capability(monkeypatch):
    monkeypatch.setenv("SMART_SEARCH_MINIMUM_PROFILE", "standard")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("EXA_API_KEY", "exa-test-secret")
    monkeypatch.setenv("FIRECRAWL_API_KEY", "firecrawl-test-secret")
    monkeypatch.setenv("ZHIPU_MCP_API_KEY", "zmcp-test-secret")
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test-secret")

    async def fake_search(self, query, platform="", ctx=None):
        return "Answer."

    async def failing_zhipu_mcp(query, count=5):
        return {
            "ok": False,
            "provider": "zhipu-mcp",
            "tool": "web_search_prime",
            "error_type": "provider_error",
            "error": "provider unavailable",
        }

    async def yes_tavily(query, max_results=6):
        return [{"url": "https://fallback.example.com", "title": "Fallback", "content": "fallback source"}]

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fake_search)
    monkeypatch.setattr(service, "zhipu_mcp_search", failing_zhipu_mcp)
    monkeypatch.setattr(service, "call_tavily_search", yes_tavily)

    result = await service.search("latest MCP status", validation="strict")

    web_attempts = [attempt for attempt in result["provider_attempts"] if attempt["capability"] == "web_search"]
    assert result["ok"] is True
    assert [attempt["provider"] for attempt in web_attempts[:2]] == ["zhipu-mcp", "tavily"]
    assert web_attempts[0]["status"] == "error"
    assert web_attempts[0]["error_type"] == "provider_error"
    assert web_attempts[1]["status"] == "ok"
    assert result["sources"][0]["provider"] == "tavily"


@pytest.mark.asyncio
async def test_search_provider_filter_can_select_openai_compatible(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")

    async def should_not_run(self, query, platform="", ctx=None):
        raise AssertionError("xAI should be filtered out")

    async def fallback_openai(self, query, platform="", ctx=None):
        return "Relay answer. https://example.com/source"

    monkeypatch.setattr(service.XAIResponsesSearchProvider, "search", should_not_run)
    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fallback_openai)

    result = await service.search("what is example", providers="openai-compatible")

    assert result["ok"] is True
    assert result["routing_decision"]["main_search_chain"] == ["openai-compatible"]
    assert [a["provider"] for a in result["provider_attempts"]] == ["openai-compatible"]


@pytest.mark.asyncio
@pytest.mark.parametrize("query", ["nba战报", "NBA比分", "今日赛程"])
async def test_balanced_current_sports_queries_use_web_search_reinforcement(monkeypatch, query):
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("EXA_API_KEY", "exa-test-secret")
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test-secret")

    async def fake_search(self, query, platform="", ctx=None):
        return "Sports answer."

    async def fake_tavily_search(query, max_results=6):
        return [{"url": "https://sports.example.com", "title": "Sports", "content": "score"}]

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fake_search)
    monkeypatch.setattr(service, "call_tavily_search", fake_tavily_search)

    result = await service.search(query, validation="balanced")

    assert result["ok"] is True
    assert result["routing_decision"]["zh_current_intent"] is True
    assert result["routing_decision"]["web_current_intent"] is True
    assert result["routing_decision"]["supplemental_paths"] == []
    assert any(attempt["capability"] == "web_search" and attempt["status"] == "ok" for attempt in result["provider_attempts"])
    assert result["sources"][0]["url"] == "https://sports.example.com"


@pytest.mark.asyncio
async def test_chinese_language_request_does_not_trigger_current_web_search(monkeypatch):
    monkeypatch.setenv("EXA_API_KEY", "exa-test")
    async def docs(*args, **kwargs):
        return {"ok": True, "results": [{"url": "https://docs.python.org", "content": "Function documentation"}]}
    monkeypatch.setattr(service, "exa_search", docs)
    result = await service.search("中文解释 Python 函数")
    assert result["ok"]
    assert not result["routing_decision"]["web_current_intent"]
    assert [a["capability"] for a in result["provider_attempts"]] == ["docs_search"]


@pytest.mark.asyncio
async def test_docs_query_routes_docs_without_current_web_search(monkeypatch):
    monkeypatch.setenv("EXA_API_KEY", "exa-test")
    async def docs(*args, **kwargs):
        return {"ok": True, "results": [{"url": "https://react.dev", "content": "Effect documentation"}]}
    monkeypatch.setattr(service, "exa_search", docs)
    result = await service.search("React useEffect API docs 中文解释")
    assert result["ok"]
    assert result["routing_decision"]["docs_intent"]
    assert [a["capability"] for a in result["provider_attempts"]] == ["docs_search"]


@pytest.mark.asyncio
async def test_strict_does_not_add_searches_to_a_source_free_answer(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test")
    async def answer(*args, **kwargs):
        return "Unverified answer."
    monkeypatch.setattr(service.XAIResponsesSearchProvider, "search", answer)
    result = await service.search("plain evergreen query", validation="strict")
    assert not result["ok"]
    assert result["content"] == ""
    assert result["error_type"] == "evidence_error"
    assert not result["partial_success"]
    assert len(result["provider_attempts"]) == 1
    assert result["routing_decision"]["supplemental_paths"] == []


@pytest.mark.asyncio
async def test_search_vertical_intent_uses_anysearch_when_configured(monkeypatch):
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("EXA_API_KEY", "exa-test-secret")
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test-secret")
    monkeypatch.setenv("ANYSEARCH_API_KEY", "as-test-secret")

    async def fake_search(self, query, platform="", ctx=None):
        return "CVE answer."

    async def fake_anysearch(query, domain="", sub_domain="", max_results=5):
        return {
            "ok": True,
            "provider": "anysearch",
            "tool": "search",
            "results": [{"url": "https://cve.example.com/openssl", "title": "OpenSSL CVE", "description": "impact"}],
        }

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fake_search)
    monkeypatch.setattr(service, "anysearch_search", fake_anysearch)

    result = await service.search("CVE-2026 OpenSSL 漏洞影响范围", validation="balanced")

    assert result["ok"] is True
    assert "vertical_search" in result["routing_decision"]["required_capabilities"]
    assert result["routing_decision"]["supplemental_paths"] == []
    assert any(attempt["capability"] == "vertical_search" and attempt["provider"] == "anysearch" and attempt["status"] == "ok" for attempt in result["provider_attempts"])
    assert any(source["provider"] == "anysearch" for source in result["sources"])


@pytest.mark.asyncio
async def test_search_respects_fallback_off_for_main_search(monkeypatch):
    monkeypatch.setenv("SMART_SEARCH_INTENT_ROUTER", "local")
    monkeypatch.setenv("XAI_API_KEY", "xai-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")

    async def failing_xai(self, query, platform="", ctx=None):
        request = httpx.Request("POST", "https://api.x.ai/v1/responses")
        response = httpx.Response(503, text="responses unavailable", request=request)
        raise httpx.HTTPStatusError("responses unavailable", request=request, response=response)

    async def should_not_run(self, query, platform="", ctx=None):
        raise AssertionError("OpenAI-compatible fallback should not run when fallback is off")

    monkeypatch.setattr(service.XAIResponsesSearchProvider, "search", failing_xai)
    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", should_not_run)

    result = await service.search("what is example", fallback="off")

    assert result["ok"] is False
    assert result["fallback_used"] is False
    assert [a["provider"] for a in result["provider_attempts"]] == ["xai-responses"]


@pytest.mark.asyncio
async def test_search_reports_invalid_xai_reasoning_effort_as_parameter_error(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test-secret")
    monkeypatch.setenv("XAI_REASONING_EFFORT", "ultra")

    result = await service.search("what is example")

    assert result["ok"] is False
    assert result["error_type"] == "parameter_error"
    assert "Invalid XAI_REASONING_EFFORT" in result["error"]


@pytest.mark.asyncio
async def test_search_reports_invalid_xai_tools_as_parameter_error(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test-secret")
    monkeypatch.setenv("XAI_TOOLS", "web_search,code_interpreter")

    result = await service.search("what is example")

    assert result["ok"] is False
    assert result["error_type"] == "parameter_error"
    assert "Invalid XAI_TOOLS" in result["error"]
    assert result["primary_sources"] == []
    assert result["extra_sources"] == []


@pytest.mark.asyncio
async def test_search_reports_primary_provider_http_error(monkeypatch):
    monkeypatch.setenv("SMART_SEARCH_INTENT_ROUTER", "local")
    monkeypatch.setenv("XAI_API_KEY", "xai-test-secret")

    async def failing_search(self, query, platform="", ctx=None):
        request = httpx.Request("POST", "https://api.x.ai/v1/responses")
        response = httpx.Response(422, text="bad tools", request=request)
        raise httpx.HTTPStatusError("bad response", request=request, response=response)

    async def should_not_hide_failure(*args, **kwargs):
        return [{"url": "https://extra.example.com"}]

    monkeypatch.setattr(service.XAIResponsesSearchProvider, "search", failing_search)
    monkeypatch.setattr(service, "call_tavily_search", should_not_hide_failure)

    result = await service.search("what is example", extra_sources=1, fallback="off")

    assert result["ok"] is False
    assert result["error_type"] == "parameter_error"
    assert result["primary_api_mode"] == "xai-responses"
    assert "422" in result["error"]
    assert "bad tools" in result["error"]
    assert result["sources"] == []
    assert result["primary_sources"] == []
    assert result["extra_sources"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("status_code,error_type", [
    (400, "parameter_error"), (401, "auth_error"), (403, "auth_error"),
    (408, "timeout"), (422, "parameter_error"), (429, "rate_limited"),
    (500, "network_error"), (None, "timeout"),
])
async def test_search_model_errors_keep_taxonomy_and_redact_credentials(monkeypatch, status_code, error_type):
    api_key = "synthetic-model-secret"
    monkeypatch.setenv("SMART_SEARCH_INTENT_ROUTER", "local")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://provider.example.test/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", api_key)
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "test-model")

    async def fail(*args, **kwargs):
        detail = f"Authorization: Bearer upstream-secret; backend repeated {api_key}"
        if status_code is None:
            raise httpx.TimeoutException(detail)
        request = httpx.Request("POST", "https://provider.example.test/v1/chat/completions")
        response = httpx.Response(status_code, text=detail, request=request)
        raise httpx.HTTPStatusError("provider failed", request=request, response=response)

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fail)
    result = await service.search("query", fallback="off")
    assert not result["ok"] and result["error_type"] == error_type
    assert result["provider_attempts"][0]["error_type"] == error_type
    assert "[REDACTED]" in result["error"]
    assert api_key not in json.dumps(result)
    assert "upstream-secret" not in json.dumps(result)


@pytest.mark.asyncio
async def test_fetch_deadline_times_out_and_skips_next_provider(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-secret")
    monkeypatch.setenv("FIRECRAWL_API_KEY", "firecrawl-secret")
    cancelled = asyncio.Event()

    async def slow_tavily(url):
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    async def forbidden_firecrawl(url, ctx=None):
        raise AssertionError("Firecrawl must not start after the fetch deadline")

    monkeypatch.setattr(service, "call_tavily_extract", slow_tavily)
    monkeypatch.setattr(service, "call_firecrawl_scrape", forbidden_firecrawl)
    result = await asyncio.wait_for(service.fetch("https://example.com", timeout_seconds=0.3), 1)

    assert result["ok"] is False
    assert result["error_type"] == "timeout"
    assert cancelled.is_set()
    assert [item["provider"] for item in result["provider_attempts"]] == ["tavily", "firecrawl"]
    assert result["provider_attempts"][0]["error_type"] == "timeout"
    assert result["provider_attempts"][1]["status"] == "skipped"
    assert result["provider_attempts"][1]["error"] == "fetch deadline exhausted"


@pytest.mark.asyncio
async def test_fetch_prefers_tavily(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-secret")

    async def yes_tavily(url):
        return "# Tavily Page"

    async def no_firecrawl(url, ctx=None):
        raise AssertionError("Firecrawl should not run when Tavily succeeds")

    monkeypatch.setattr(service, "call_tavily_extract", yes_tavily)
    monkeypatch.setattr(service, "call_firecrawl_scrape", no_firecrawl)

    result = await service.fetch("https://example.com")

    assert result["ok"] is True
    assert result["provider"] == "tavily"
    assert result["content"] == "# Tavily Page"


@pytest.mark.asyncio
async def test_fetch_fallbacks_to_firecrawl(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-secret")
    monkeypatch.setenv("FIRECRAWL_API_KEY", "firecrawl-secret")

    async def no_tavily(url):
        return None

    async def yes_firecrawl(url, ctx=None):
        return "# Page"

    monkeypatch.setattr(service, "call_tavily_extract", no_tavily)
    monkeypatch.setattr(service, "call_firecrawl_scrape", yes_firecrawl)

    result = await service.fetch("https://example.com")

    assert result["ok"] is True
    assert result["provider"] == "firecrawl"
    assert result["content"] == "# Page"


@pytest.mark.asyncio
async def test_fetch_uses_shared_chain_and_falls_back_after_jina_quality_error(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-secret")
    monkeypatch.setenv("JINA_API_KEY", "jina-secret")
    monkeypatch.setenv("FIRECRAWL_API_KEY", "firecrawl-secret")

    async def no_tavily(url):
        return None

    async def bad_jina(url):
        return {"ok": False, "provider": "jina", "error_type": "quality_error", "error": "challenge"}

    async def yes_firecrawl(url, ctx=None):
        return "# Page"

    monkeypatch.setattr(service, "call_tavily_extract", no_tavily)
    monkeypatch.setattr(service, "jina_fetch", bad_jina)
    monkeypatch.setattr(service, "call_firecrawl_scrape", yes_firecrawl)

    result = await service.fetch("https://example.com")

    assert result["ok"] is True
    assert result["provider"] == "firecrawl"
    assert [a["provider"] for a in result["provider_attempts"]] == ["tavily", "jina", "firecrawl"]
    assert result["provider_attempts"][1]["error_type"] == "quality_error"


@pytest.mark.asyncio
async def test_search_known_url_uses_same_fetch_chain_as_fetch(monkeypatch):
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://api.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "sk-test-secret")
    monkeypatch.setenv("EXA_API_KEY", "exa-secret")
    monkeypatch.setenv("JINA_API_KEY", "jina-secret")

    async def fake_search(self, query, platform="", ctx=None):
        return "Answer."

    captured = {}

    async def yes_jina(url):
        captured["url"] = url
        return {"ok": True, "provider": "jina", "url": url, "content": "# Jina Page"}

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fake_search)
    monkeypatch.setattr(service, "jina_fetch", yes_jina)

    result = await service.search("请抓取 https://example.com/docs?x=1 后总结", validation="balanced")

    assert result["ok"] is True
    assert captured["url"] == "https://example.com/docs?x=1"
    attempts = [a for a in result["provider_attempts"] if a["capability"] == "web_fetch"]
    assert [a["provider"] for a in attempts] == ["jina"]
    assert result["sources"][0]["provider"] == "jina"


@pytest.mark.asyncio
async def test_fetch_reports_config_error_without_extract_keys(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.delenv("FIRECRAWL_API_KEY", raising=False)

    async def no_tavily(url):
        return None

    async def no_firecrawl(url, ctx=None):
        return None

    monkeypatch.setattr(service, "call_tavily_extract", no_tavily)
    monkeypatch.setattr(service, "call_firecrawl_scrape", no_firecrawl)

    result = await service.fetch("https://example.com")

    assert result["ok"] is False
    assert result["error_type"] == "config_error"


@pytest.mark.asyncio
async def test_fetch_reports_network_error_when_providers_fail(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-secret")
    monkeypatch.setenv("FIRECRAWL_API_KEY", "firecrawl-secret")

    async def no_tavily(url):
        return None

    async def no_firecrawl(url, ctx=None):
        return None

    monkeypatch.setattr(service, "call_tavily_extract", no_tavily)
    monkeypatch.setattr(service, "call_firecrawl_scrape", no_firecrawl)

    result = await service.fetch("https://example.com")

    assert result["ok"] is False
    assert result["error_type"] == "network_error"


@pytest.mark.asyncio
async def test_tavily_custom_base_is_used_for_search_extract_and_map(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test-secret")
    monkeypatch.setenv("TAVILY_API_URL", "https://tavily.example.com/api/tavily")
    calls = []

    class FakeAsyncClient:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def post(self, url, headers, json):
            calls.append((url, json))
            if url.endswith("/search"):
                payload = {"results": [{"title": "Search", "url": "https://example.com", "content": "body", "score": 0.9}]}
            elif url.endswith("/extract"):
                payload = {"results": [{"raw_content": "# Extracted"}], "failed_results": []}
            elif url.endswith("/map"):
                payload = {"base_url": json["url"], "results": ["https://example.com/docs"], "response_time": 0.1}
            else:
                payload = {}
            return httpx.Response(200, json=payload, request=httpx.Request("POST", url))

    monkeypatch.setattr(service.httpx, "AsyncClient", FakeAsyncClient)

    search_result = await service.call_tavily_search("query", max_results=1)
    extract_result = await service.call_tavily_extract("https://example.com")
    map_result = await service.call_tavily_map("https://example.com", timeout=1)

    assert [call[0] for call in calls] == [
        "https://tavily.example.com/api/tavily/search",
        "https://tavily.example.com/api/tavily/extract",
        "https://tavily.example.com/api/tavily/map",
    ]
    assert search_result[0]["url"] == "https://example.com"
    assert extract_result == "# Extracted"
    assert map_result["ok"] is True
    assert map_result["results"] == ["https://example.com/docs"]


@pytest.mark.asyncio
async def test_firecrawl_custom_base_is_used_for_search_and_scrape(monkeypatch):
    monkeypatch.setenv("FIRECRAWL_API_KEY", "firecrawl-test-secret")
    monkeypatch.setenv("FIRECRAWL_API_URL", "https://firecrawl.example.com/v2")
    calls = []

    class FakeAsyncClient:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def post(self, url, headers, json):
            calls.append((url, json))
            if url.endswith("/search"):
                payload = {"data": {"web": [{"title": "Result", "url": "https://example.com", "description": "desc"}]}}
            elif url.endswith("/scrape"):
                payload = {"data": {"markdown": "# Scraped"}}
            else:
                payload = {}
            return httpx.Response(200, json=payload, request=httpx.Request("POST", url))

    monkeypatch.setattr(service.httpx, "AsyncClient", FakeAsyncClient)

    search_result = await service.call_firecrawl_search("query", limit=1)
    scrape_result = await service.call_firecrawl_scrape("https://example.com")

    assert [call[0] for call in calls] == [
        "https://firecrawl.example.com/v2/search",
        "https://firecrawl.example.com/v2/scrape",
    ]
    assert search_result[0]["url"] == "https://example.com"
    assert scrape_result == "# Scraped"


@pytest.mark.asyncio
async def test_exa_search_passes_parameters(monkeypatch):
    monkeypatch.setenv("EXA_API_KEY", "exa-secret")
    captured = {}

    async def fake_search(self, **kwargs):
        captured.update(kwargs)
        return json.dumps({"ok": True, "results": [], "total": 0})

    monkeypatch.setattr(service.ExaSearchProvider, "search", fake_search)

    result = await service.exa_search(
        "python docs",
        num_results=2,
        include_text=True,
        include_domains="docs.python.org,developer.mozilla.org",
    )

    assert result["ok"] is True
    assert captured["num_results"] == 2
    assert captured["include_text"] is True
    assert captured["include_domains"] == ["docs.python.org", "developer.mozilla.org"]


@pytest.mark.asyncio
async def test_exa_search_accepts_powershell_split_domain_filter(monkeypatch):
    monkeypatch.setenv("EXA_API_KEY", "exa-secret")
    captured = {}

    async def fake_search(self, **kwargs):
        captured.update(kwargs)
        return json.dumps({"ok": True, "results": [], "total": 0})

    monkeypatch.setattr(service.ExaSearchProvider, "search", fake_search)

    result = await service.exa_search(
        "freertos release",
        include_domains="github.com freertos.org",
        exclude_domains=["youtube.com", "x.com linkedin.com"],
    )

    assert result["ok"] is True
    assert captured["include_domains"] == ["github.com", "freertos.org"]
    assert captured["exclude_domains"] == ["youtube.com", "x.com", "linkedin.com"]


@pytest.mark.asyncio
async def test_exa_search_normalizes_error_json(monkeypatch):
    monkeypatch.setenv("EXA_API_KEY", "exa-secret")

    async def fake_search(self, **kwargs):
        return json.dumps({"ok": False, "error": "exa failed"})

    monkeypatch.setattr(service.ExaSearchProvider, "search", fake_search)

    result = await service.exa_search("python docs")

    assert result["ok"] is False
    assert result["error_type"] == "network_error"
    assert result["error"] == "exa failed"


@pytest.mark.asyncio
async def test_exa_search_preserves_provider_error_type(monkeypatch):
    monkeypatch.setenv("EXA_API_KEY", "exa-secret")

    async def fake_search(self, **kwargs):
        return json.dumps({"ok": False, "error_type": "parameter_error", "error": "HTTP 400: Bad Request"})

    monkeypatch.setattr(service.ExaSearchProvider, "search", fake_search)

    result = await service.exa_search("python docs")

    assert result["ok"] is False
    assert result["error_type"] == "parameter_error"
    assert result["error"] == "HTTP 400: Bad Request"


@pytest.mark.asyncio
async def test_anysearch_service_wrappers_decode_provider_json(monkeypatch):
    calls = []

    class FakeAnySearchProvider:
        def __init__(self, api_url, api_key, timeout):
            calls.append(("init", api_url, api_key, timeout))

        async def get_sub_domains(self, domain=""):
            calls.append(("domains", domain))
            return json.dumps({"ok": True, "provider": "anysearch", "tool": "get_sub_domains", "domain": domain})

        async def vertical_search(self, query, domain="", sub_domain="", max_results=5, sub_domain_params=None):
            calls.append(("search", query, domain, sub_domain, max_results, sub_domain_params))
            return json.dumps({"ok": True, "provider": "anysearch", "tool": "search", "query": query})

        async def extract(self, url, max_length=20000):
            calls.append(("extract", url, max_length))
            return json.dumps({"ok": True, "provider": "anysearch", "tool": "extract", "url": url})

        async def batch_search(self, queries, max_results=3):
            calls.append(("batch", queries, max_results))
            return json.dumps({"ok": True, "provider": "anysearch", "tool": "batch_search", "results": []})

    monkeypatch.setenv("ANYSEARCH_API_URL", "https://anysearch.example.com/mcp")
    monkeypatch.setenv("ANYSEARCH_API_KEY", "as-test-secret")
    monkeypatch.setenv("ANYSEARCH_TIMEOUT_SECONDS", "7")
    monkeypatch.setattr(service, "AnySearchProvider", FakeAnySearchProvider)

    domains = await service.anysearch_domains("security")
    search = await service.anysearch_search(
        "CVE-2024-3094",
        domain="security",
        sub_domain="vuln",
        max_results=2,
        sub_domain_params={"type": "cve", "value": "CVE-2024-3094"},
    )
    extract = await service.anysearch_extract("https://example.com", max_length=123)
    batch = await service.anysearch_batch(["a", "b"], max_results=1)

    assert domains["tool"] == "get_sub_domains"
    assert search["query"] == "CVE-2024-3094"
    assert extract["url"] == "https://example.com"
    assert batch["tool"] == "batch_search"
    assert calls == [
        ("init", "https://anysearch.example.com/mcp", "as-test-secret", 7.0),
        ("domains", "security"),
        ("init", "https://anysearch.example.com/mcp", "as-test-secret", 7.0),
        ("search", "CVE-2024-3094", "security", "vuln", 2, {"type": "cve", "value": "CVE-2024-3094"}),
        ("init", "https://anysearch.example.com/mcp", "as-test-secret", 7.0),
        ("extract", "https://example.com", 123),
        ("init", "https://anysearch.example.com/mcp", "as-test-secret", 7.0),
        ("batch", ["a", "b"], 1),
    ]


@pytest.mark.asyncio
async def test_anysearch_service_parse_error(monkeypatch):
    class FakeAnySearchProvider:
        def __init__(self, api_url, api_key, timeout):
            pass

        async def get_sub_domains(self, domain=""):
            return "not json"

    monkeypatch.setattr(service, "AnySearchProvider", FakeAnySearchProvider)

    result = await service.anysearch_domains()

    assert result["ok"] is False
    assert result["error_type"] == "parse_error"
    assert result["provider"] == "anysearch"


@pytest.mark.asyncio
async def test_sciverse_service_wrappers_decode_provider_json(monkeypatch):
    calls = []

    class FakeSciverseProvider:
        def __init__(self, api_url, api_token, timeout):
            calls.append(("init", api_url, api_token, timeout))

        async def list_catalog(self, collection="papers", include_sample_values=False, include_field_stats=False):
            calls.append(("catalog", collection, include_sample_values, include_field_stats))
            return json.dumps({"ok": True, "provider": "sciverse", "tool": "list_catalog", "fields": []})

        async def search_papers(self, **kwargs):
            calls.append(("search", kwargs))
            return json.dumps({"ok": True, "provider": "sciverse", "tool": "search_papers", "query": kwargs.get("query")})

        async def semantic_search(self, query, top_k=10, retrieval="hybrid", source_types=None):
            calls.append(("semantic", query, top_k, retrieval, source_types))
            return json.dumps({"ok": True, "provider": "sciverse", "tool": "semantic_search", "query": query})

        async def read_content(self, doc_id, offset=0, limit=4096):
            calls.append(("read", doc_id, offset, limit))
            return json.dumps({"ok": True, "provider": "sciverse", "tool": "read_content", "doc_id": doc_id})

        async def list_paper_relations(self, unique_id, relation="CITATIONS", page=1, page_size=25):
            calls.append(("relations", unique_id, relation, page, page_size))
            return json.dumps({"ok": True, "provider": "sciverse", "tool": "list_paper_relations", "unique_id": unique_id})

    monkeypatch.setenv("SCIVERSE_API_URL", "https://sciverse.example.com")
    monkeypatch.setenv("SCIVERSE_API_TOKEN", "sciverse-test-secret")
    monkeypatch.setenv("SCIVERSE_TIMEOUT_SECONDS", "7")
    monkeypatch.setattr(service, "SciverseProvider", FakeSciverseProvider)

    catalog = await service.sciverse_catalog(collection="papers", include_sample_values=True)
    search = await service.sciverse_search(
        "transformer retrieval",
        year_from=2020,
        filters_advanced=[{"field": "year", "op": ">=", "value": 2020}],
        page_size=5,
    )
    semantic = await service.sciverse_semantic("attention mechanism", top_k=3, mode="balanced", source_types=["web"])
    read = await service.sciverse_read("doc-1", offset=10, limit=100)
    relations = await service.sciverse_relations("paper-1", relation="REFERENCES", page=2, page_size=25)

    assert catalog["tool"] == "list_catalog"
    assert search["query"] == "transformer retrieval"
    assert semantic["query"] == "attention mechanism"
    assert read["doc_id"] == "doc-1"
    assert relations["unique_id"] == "paper-1"
    assert calls == [
        ("init", "https://sciverse.example.com", "sciverse-test-secret", 7.0),
        ("catalog", "papers", True, False),
        ("init", "https://sciverse.example.com", "sciverse-test-secret", 7.0),
        (
            "search",
            {
                "query": "transformer retrieval",
                "filters": [
                    {"field": "publication_published_year", "operator": "FILTER_OP_GTE", "value": 2020},
                    {"field": "year", "operator": "FILTER_OP_GTE", "value": 2020},
                ],
                "sort": [],
                "freshness_boost": "NONE",
                "page": 1,
                "page_size": 5,
            },
        ),
        ("init", "https://sciverse.example.com", "sciverse-test-secret", 7.0),
        ("semantic", "attention mechanism", 3, "hybrid", ["web"]),
        ("init", "https://sciverse.example.com", "sciverse-test-secret", 7.0),
        ("read", "doc-1", 10, 100),
        ("init", "https://sciverse.example.com", "sciverse-test-secret", 7.0),
        ("relations", "paper-1", "REFERENCES", 2, 25),
    ]
    assert semantic["warnings"] == ["--mode is deprecated and maps to --retrieval hybrid; use --retrieval hybrid|milvus|es."]


@pytest.mark.asyncio
async def test_sciverse_service_rejects_current_schema_conflicts_before_provider(monkeypatch):
    class FakeSciverseProvider:
        def __init__(self, *args, **kwargs):
            raise AssertionError("invalid Sciverse requests must not construct a provider")

    monkeypatch.setattr(service, "SciverseProvider", FakeSciverseProvider)

    unsupported_catalog_collection = await service.sciverse_catalog(collection="authors")
    query_and_sort = await service.sciverse_search("query", sort_by_year="desc")
    unsupported_collection = await service.sciverse_search("", collection="authors")
    incompatible_retrieval = await service.sciverse_semantic("query", retrieval="milvus", mode="balanced")

    assert unsupported_catalog_collection["error_type"] == "parameter_error"
    assert "collection=papers only" in unsupported_catalog_collection["error"]
    assert query_and_sort["error_type"] == "parameter_error"
    assert "query together with sort" in query_and_sort["error"]
    assert unsupported_collection["error_type"] == "parameter_error"
    assert "collection=papers only" in unsupported_collection["error"]
    assert incompatible_retrieval["error_type"] == "parameter_error"
    assert "conflicts" in incompatible_retrieval["error"]


@pytest.mark.asyncio
async def test_sciverse_service_parse_error(monkeypatch):
    class FakeSciverseProvider:
        def __init__(self, api_url, api_token, timeout):
            pass

        async def list_catalog(self, collection="papers", include_sample_values=False, include_field_stats=False):
            return "not json"

    monkeypatch.setattr(service, "SciverseProvider", FakeSciverseProvider)

    result = await service.sciverse_catalog()

    assert result["ok"] is False
    assert result["error_type"] == "parse_error"
    assert result["provider"] == "sciverse"


@pytest.mark.asyncio
async def test_doctor_redacts_secret_and_reports_config_error(monkeypatch):
    monkeypatch.setenv("UNSUPPORTED_SECRET_KEY", "placeholder-test-secret")

    result = await service.doctor()
    dumped = json.dumps(result, ensure_ascii=False)

    assert "placeholder-test-secret" not in dumped
    assert "❌" not in dumped
    assert "✅" not in dumped
    assert result["ok"] is False
    assert result["error_type"] == "config_error"
    assert result["primary_connection_test"]["status"] == "not_required"


@pytest.mark.asyncio
async def test_diagnose_openai_compatible_reports_missing_config(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)

    result = await service.diagnose_openai_compatible()

    assert result["ok"] is False
    assert result["error_type"] == "config_error"
    assert "OPENAI_COMPATIBLE_API_URL" in result["missing"]
    assert "OPENAI_COMPATIBLE_API_KEY" in result["missing"]
    assert result["summary"] == "OpenAI-compatible 配置不完整。"


@pytest.mark.asyncio
async def test_diagnose_openai_compatible_timeout_after_quick_chat(monkeypatch):
    async def fake_web(*args, **kwargs):
        return {"name": "联网搜索能力", "status": "ok", "message": "返回 1 个来源", "has_content": True}

    monkeypatch.setattr(service, "_probe_openai_compatible_web_search", fake_web)
    async def models(*args): return []
    monkeypatch.setattr(service, "fetch_available_models", models)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")

    async def fake_quick(api_url, api_key, model):
        return {"status": "ok", "message": "chat ok", "response_time_ms": 12.0}

    async def fake_probe(api_url, api_key, model, *, stream, timeout_seconds):
        return {
            "name": f"真实 search 请求 (stream={'true' if stream else 'false'})",
            "status": "timeout",
            "message": "请求超时",
            "response_time_ms": timeout_seconds * 1000,
            "has_content": False,
            "stream": stream,
        }

    monkeypatch.setattr(service, "_test_primary_chat_completion", fake_quick)
    monkeypatch.setattr(service, "_probe_openai_compatible_search_shape", fake_probe)

    result = await service.diagnose_openai_compatible(timeout_seconds=3)
    dumped = json.dumps(result, ensure_ascii=False)

    assert result["ok"] is False
    assert result["error_type"] == "network_error"
    assert "真实 search 形态超时" in result["summary"]
    assert "上游模型或中转站" in result["recommendation"]
    assert "relay-test-secret" not in dumped
    assert service.config._mask_api_key("relay-test-secret") in dumped


@pytest.mark.asyncio
async def test_diagnose_openai_compatible_recommends_stream_when_only_stream_works(monkeypatch):
    async def fake_web(*args, **kwargs):
        return {"name": "联网搜索能力", "status": "ok", "message": "返回 1 个来源", "has_content": True}

    monkeypatch.setattr(service, "_probe_openai_compatible_web_search", fake_web)
    async def models(*args): return []
    monkeypatch.setattr(service, "fetch_available_models", models)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")

    async def fake_quick(api_url, api_key, model):
        return {"status": "ok", "message": "chat ok", "response_time_ms": 12.0}

    async def fake_probe(api_url, api_key, model, *, stream, timeout_seconds):
        return {
            "name": "probe",
            "status": "ok" if stream else "timeout",
            "message": "ok" if stream else "timeout",
            "response_time_ms": 1.0,
            "has_content": stream,
            "stream": stream,
        }

    monkeypatch.setattr(service, "_test_primary_chat_completion", fake_quick)
    monkeypatch.setattr(service, "_probe_openai_compatible_search_shape", fake_probe)

    result = await service.diagnose_openai_compatible()

    assert result["ok"] is False
    assert "流式请求可用" in result["summary"]
    assert "OPENAI_COMPATIBLE_STREAM=true" in result["recommendation"]


@pytest.mark.asyncio
async def test_diagnose_openai_compatible_recommends_no_stream_when_stream_fails(monkeypatch):
    async def fake_web(*args, **kwargs):
        return {"name": "联网搜索能力", "status": "ok", "message": "返回 1 个来源", "has_content": True}

    monkeypatch.setattr(service, "_probe_openai_compatible_web_search", fake_web)
    async def models(*args): return []
    monkeypatch.setattr(service, "fetch_available_models", models)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")

    async def fake_quick(api_url, api_key, model):
        return {"status": "ok", "message": "chat ok", "response_time_ms": 12.0}

    async def fake_probe(api_url, api_key, model, *, stream, timeout_seconds):
        return {
            "name": "probe",
            "status": "timeout" if stream else "ok",
            "message": "timeout" if stream else "ok",
            "response_time_ms": 1.0,
            "has_content": not stream,
            "stream": stream,
        }

    monkeypatch.setattr(service, "_test_primary_chat_completion", fake_quick)
    monkeypatch.setattr(service, "_probe_openai_compatible_search_shape", fake_probe)

    result = await service.diagnose_openai_compatible()

    assert result["ok"] is False
    assert "非流式请求可用" in result["summary"]
    assert "OPENAI_COMPATIBLE_STREAM=false" in result["recommendation"]


@pytest.mark.asyncio
async def test_diagnose_openai_compatible_reports_ok_when_both_search_shapes_work(monkeypatch):
    async def fake_web(*args, **kwargs):
        return {"name": "联网搜索能力", "status": "ok", "message": "返回 1 个来源", "has_content": True}

    monkeypatch.setattr(service, "_probe_openai_compatible_web_search", fake_web)
    async def models(*args): return []
    monkeypatch.setattr(service, "fetch_available_models", models)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")

    async def fake_quick(api_url, api_key, model):
        return {"status": "ok", "message": "chat ok", "response_time_ms": 12.0}

    async def fake_probe(api_url, api_key, model, *, stream, timeout_seconds):
        return {"name": "probe", "status": "ok", "message": "ok", "response_time_ms": 1.0, "has_content": True, "stream": stream}

    monkeypatch.setattr(service, "_test_primary_chat_completion", fake_quick)
    monkeypatch.setattr(service, "_probe_openai_compatible_search_shape", fake_probe)

    result = await service.diagnose_openai_compatible()

    assert result["ok"] is True
    assert result["error_type"] == ""
    assert "主链路正常" in result["summary"]


@pytest.mark.asyncio
async def test_diagnose_openai_compatible_uses_responses_mode_for_every_probe(monkeypatch):
    async def fake_web(*args, **kwargs):
        assert kwargs["api_mode"] == "responses"
        return {"name": "联网搜索能力", "status": "ok", "message": "返回 1 个来源", "has_content": True}

    monkeypatch.setattr(service, "_probe_openai_compatible_web_search", fake_web)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1/responses/")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_MODE", "responses")
    probed_modes = []

    async def fake_quick(api_url, api_key, model, *, api_mode):
        assert api_mode == "responses"
        return {"status": "ok", "message": "responses ok", "response_time_ms": 1.0, "has_content": True}

    async def fake_probe(api_url, api_key, model, *, stream, timeout_seconds, api_mode="chat-completions"):
        probed_modes.append(api_mode)
        return {
            "name": "probe",
            "status": "ok",
            "message": "ok",
            "response_time_ms": 1.0,
            "has_content": True,
            "stream": stream,
        }

    async def fake_models(*args):
        return []

    monkeypatch.setattr(service, "_test_openai_compatible_primary", fake_quick)
    monkeypatch.setattr(service, "_probe_openai_compatible_search_shape", fake_probe)
    monkeypatch.setattr(service, "fetch_available_models", fake_models)

    result = await service.diagnose_openai_compatible(timeout_seconds=3)

    assert result["ok"] is True
    assert result["configured_api_mode"] == "responses"
    assert result["endpoint"] == "https://relay.example.com/v1/responses"
    assert probed_modes == ["responses", "responses"]


@pytest.mark.asyncio
async def test_diagnose_rejects_invalid_api_mode_without_probe(monkeypatch):
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_MODE", "invalid")

    async def should_not_probe(*args, **kwargs):
        raise AssertionError("diagnose should reject invalid mode locally")

    monkeypatch.setattr(service, "_probe_openai_compatible_search_shape", should_not_probe)
    monkeypatch.setattr(service, "_probe_openai_compatible_web_search", should_not_probe)

    result = await service.diagnose_openai_compatible()

    assert result["ok"] is False
    assert result["error_type"] == "parameter_error"
    assert "Invalid OPENAI_COMPATIBLE_API_MODE" in result["error"]


@pytest.mark.asyncio
@pytest.mark.parametrize("web_status", ["warning", "ok"])
async def test_diagnose_web_search_capability_does_not_change_connectivity_ok(monkeypatch, web_status):
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test")

    async def fake_quick(*args, **kwargs):
        return {"status": "ok", "message": "chat ok", "has_content": True}

    async def fake_probe(*args, **kwargs):
        return {"name": "probe", "status": "ok", "message": "ok", "has_content": True}

    async def fake_web(*args, **kwargs):
        return {"name": "联网搜索能力", "status": web_status,
                "message": "返回 1 个来源" if web_status == "ok" else "Search model reported that it has no web search access（no_web_search）",
                "has_content": True}

    async def fake_models(*args):
        return []

    monkeypatch.setattr(service, "_test_primary_chat_completion", fake_quick)
    monkeypatch.setattr(service, "_probe_openai_compatible_search_shape", fake_probe)
    monkeypatch.setattr(service, "_probe_openai_compatible_web_search", fake_web)
    monkeypatch.setattr(service, "fetch_available_models", fake_models)
    result = await service.diagnose_openai_compatible()

    assert result["ok"] is True
    assert result["web_search_capable"] is (web_status == "ok")
    assert result["checks"][3]["name"] == "联网搜索能力"
    assert result["checks"][3]["status"] == web_status
    if web_status == "warning":
        assert "OPENAI_COMPATIBLE_TOOLS=web_search" in result["recommendation"]
        assert "XAI_API_URL" not in result["recommendation"]


@pytest.mark.asyncio
async def test_diagnose_sends_configured_tools_with_search_probes_only(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "gpt-6.1-sol")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_MODE", "responses")
    monkeypatch.setenv("OPENAI_COMPATIBLE_TOOLS", "web_search")
    seen = {}

    async def fake_quick(api_url, api_key, model, *, api_mode):
        seen["quick"] = api_mode
        return {"status": "ok", "message": "ok", "has_content": True}

    async def fake_probe(api_url, api_key, model, *, stream, timeout_seconds, api_mode, tools):
        seen.setdefault("probe_tools", []).append(tools)
        return {"name": "probe", "status": "ok", "message": "ok", "has_content": True}

    async def fake_web(api_url, api_key, model, *, api_mode, stream, timeout_seconds, tools):
        seen["web_tools"] = tools
        return {"name": "联网搜索能力", "status": "warning", "message": "no sources", "has_content": True}

    async def fake_models(*args):
        return []

    monkeypatch.setattr(service, "_test_openai_compatible_primary", fake_quick)
    monkeypatch.setattr(service, "_probe_openai_compatible_search_shape", fake_probe)
    monkeypatch.setattr(service, "_probe_openai_compatible_web_search", fake_web)
    monkeypatch.setattr(service, "fetch_available_models", fake_models)
    result = await service.diagnose_openai_compatible()

    assert seen == {"quick": "responses", "probe_tools": [["web_search"], ["web_search"]], "web_tools": ["web_search"]}
    assert result["configured_tools"] == ["web_search"]
    assert "web_search" in result["recommendation"] and "OPENAI_COMPATIBLE_TOOLS" in result["recommendation"]
    assert "OPENAI_COMPATIBLE_TOOLS=web_search" not in result["recommendation"]


@pytest.mark.asyncio
async def test_diagnose_reports_a_rate_limit_instead_of_a_broken_route(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "sk-test")
    limited = {"status": "warning", "message": "HTTP 429: Rate limit reached", "http_status": 429, "has_content": False}

    async def fake_quick(api_url, api_key, model):
        return {"status": "ok", "message": "ok", "http_status": 200}

    async def fake_probe(*args, **kwargs):
        return {"name": "probe", **limited}

    async def fake_web(*args, **kwargs):
        return {"name": "联网搜索能力", "status": "error", "message": "HTTP 429", "has_content": False}

    async def fake_models(*args):
        return []

    monkeypatch.setattr(service, "_test_primary_chat_completion", fake_quick)
    monkeypatch.setattr(service, "_probe_openai_compatible_search_shape", fake_probe)
    monkeypatch.setattr(service, "_probe_openai_compatible_web_search", fake_web)
    monkeypatch.setattr(service, "fetch_available_models", fake_models)
    result = await service.diagnose_openai_compatible()

    assert result["ok"] is False
    assert result["error_type"] == "rate_limited"
    assert "429" in result["summary"]
    assert "OPENAI_COMPATIBLE_TOOLS" not in result["recommendation"]


@pytest.mark.asyncio
async def test_diagnose_rejects_tools_without_responses_mode_without_probe(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_COMPATIBLE_TOOLS", "web_search")

    async def should_not_probe(*args, **kwargs):
        raise AssertionError("diagnose should reject the tools setting locally")

    monkeypatch.setattr(service, "_probe_openai_compatible_search_shape", should_not_probe)
    monkeypatch.setattr(service, "_probe_openai_compatible_web_search", should_not_probe)
    result = await service.diagnose_openai_compatible()

    assert result["ok"] is False
    assert result["error_type"] == "parameter_error"
    assert result["configured_api_mode"] == "chat-completions"
    assert "OPENAI_COMPATIBLE_API_MODE=responses" in result["error"]


@pytest.mark.asyncio
async def test_doctor_reports_invalid_validation_config(monkeypatch):
    async def probe(*args): return {"status": "ok"}
    monkeypatch.setattr(service, "_safe_test_main_provider_connection", probe)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://api.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "sk-test-secret")
    monkeypatch.setenv("SMART_SEARCH_VALIDATION_LEVEL", "banana")

    result = await service.doctor()

    assert result["ok"] is False
    assert result["error_type"] == "parameter_error"
    assert "Invalid SMART_SEARCH_VALIDATION_LEVEL" in result["error"]
    assert result["SMART_SEARCH_VALIDATION_LEVEL"] == "banana"


@pytest.mark.asyncio
async def test_primary_connection_checks_chat_even_when_models_endpoint_fails(monkeypatch):
    calls = []

    class FakeAsyncClient:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def get(self, url, headers):
            calls.append(("get", url))
            return httpx.Response(
                401,
                json={"error": {"message": "models blocked"}},
                request=httpx.Request("GET", url),
            )

        async def post(self, url, headers, json):
            calls.append(("post", url, json["model"]))
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "ok"}}]},
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr(service.httpx, "AsyncClient", FakeAsyncClient)

    result = await service._test_primary_connection("https://api.example.com/v1", "sk-test-secret", "grok-4.3")

    assert result["status"] == "ok"
    assert result["chat_completion_test"]["status"] == "ok"
    assert result["models_endpoint_test"]["status"] == "warning"
    assert calls[0] == ("post", "https://api.example.com/v1/chat/completions", "grok-4.3")
    assert calls[1] == ("get", "https://api.example.com/v1/models")


@pytest.mark.asyncio
async def test_primary_connection_keeps_chat_ok_when_models_probe_errors(monkeypatch):
    calls = []

    class FakeAsyncClient:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def get(self, url, headers):
            calls.append(("get", url))
            raise httpx.ConnectError("models unavailable", request=httpx.Request("GET", url))

        async def post(self, url, headers, json):
            calls.append(("post", url, json["model"]))
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "ok"}}]},
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr(service.httpx, "AsyncClient", FakeAsyncClient)

    result = await service._test_primary_connection("https://api.example.com/v1", "sk-test-secret", "grok-4.3")

    assert result["status"] == "ok"
    assert result["chat_completion_test"]["status"] == "ok"
    assert result["models_endpoint_test"]["status"] == "warning"
    assert "模型列表接口请求失败" in result["models_endpoint_test"]["message"]
    assert calls[0] == ("post", "https://api.example.com/v1/chat/completions", "grok-4.3")
    assert calls[1] == ("get", "https://api.example.com/v1/models")


@pytest.mark.asyncio
async def test_doctor_uses_responses_endpoint_for_explicit_xai_config(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test-secret")
    calls = []

    class FakeAsyncClient:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def post(self, url, headers, json):
            calls.append((url, json))
            return httpx.Response(
                200,
                json={"output": [{"content": [{"type": "output_text", "text": "ok"}]}]},
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr(service.httpx, "AsyncClient", FakeAsyncClient)

    result = await service.doctor()

    assert result["ok"] is True
    assert result["primary_api_mode"] == "xai-responses"
    assert result["primary_api_mode_source"] == "config_file"
    assert result["primary_connection_test"]["status"] == "ok"
    assert calls[0][0] == "https://api.x.ai/v1/responses"
    assert "tools" not in calls[0][1]


@pytest.mark.asyncio
async def test_doctor_uses_chat_completions_for_only_openai_compatible_config(monkeypatch):
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    calls = []

    class FakeAsyncClient:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def get(self, url, headers):
            calls.append(("get", url))
            return httpx.Response(
                200,
                json={"data": [{"id": "relay-model"}]},
                request=httpx.Request("GET", url),
            )

        async def post(self, url, headers, json):
            calls.append(("post", url, json))
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "ok"}}]},
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr(service.httpx, "AsyncClient", FakeAsyncClient)

    result = await service.doctor()

    assert result["primary_api_mode"] == "chat-completions"
    assert result["primary_connection_test"]["status"] == "ok"
    assert result["primary_connection_test"]["chat_completion_test"]["status"] == "ok"
    assert result["primary_connection_test"]["models_endpoint_test"]["status"] == "ok"
    assert list(result["main_search_connection_tests"]) == ["openai-compatible"]
    assert result["capability_status"]["main_search"]["configured"] == ["openai-compatible"]
    assert calls[0][0] == "post"
    assert calls[0][1] == "https://relay.example.com/v1/chat/completions"
    assert calls[1] == ("get", "https://relay.example.com/v1/models")


@pytest.mark.asyncio
async def test_doctor_uses_responses_for_explicit_openai_compatible_mode(monkeypatch):
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1/responses/")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_MODE", "responses")
    calls = []

    class FakeAsyncClient:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def get(self, url, headers):
            calls.append(("get", url))
            return httpx.Response(
                200,
                json={"data": [{"id": "relay-model"}]},
                request=httpx.Request("GET", url),
            )

        async def post(self, url, headers, json):
            calls.append(("post", url, json))
            return httpx.Response(
                200,
                json={"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": "ok"}]}]},
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr(service.httpx, "AsyncClient", FakeAsyncClient)

    result = await service.doctor()

    assert result["primary_api_mode"] == "responses"
    assert result["OPENAI_COMPATIBLE_API_MODE"] == "responses"
    assert result["openai_compatible_endpoint"] == "https://relay.example.com/v1/responses"
    assert result["primary_connection_test"]["status"] == "ok"
    assert result["primary_connection_test"]["api_mode"] == "responses"
    assert calls[0][0] == "post"
    assert calls[0][1] == "https://relay.example.com/v1/responses"
    assert "input" in calls[0][2]
    assert "messages" not in calls[0][2]
    assert "tools" not in calls[0][2]
    assert calls[1] == ("get", "https://relay.example.com/v1/models")


@pytest.mark.asyncio
async def test_doctor_tests_main_providers_independently(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("EXA_API_KEY", "exa-test-secret")
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test-secret")

    async def fake_xai(*args, **kwargs):
        raise httpx.TimeoutException("xai timeout")

    async def fake_openai(api_url, api_key, model):
        return {"status": "ok", "message": "relay ok"}

    monkeypatch.setattr(service, "_test_primary_responses", fake_xai)
    monkeypatch.setattr(service, "_test_primary_connection", fake_openai)
    async def fake_exa_connection():
        return {"status": "ok", "message": "exa ok"}

    async def fake_tavily_connection():
        return {"status": "ok", "message": "tavily ok"}

    async def fake_jina_connection():
        return {"status": "not_configured", "message": "missing"}

    async def fake_zhipu_mcp_connection():
        return {"status": "not_configured", "message": "missing"}

    monkeypatch.setattr(service, "_test_exa_connection", fake_exa_connection)
    monkeypatch.setattr(service, "_test_tavily_connection", fake_tavily_connection)
    monkeypatch.setattr(service, "_test_jina_connection", fake_jina_connection)
    monkeypatch.setattr(service, "_test_zhipu_mcp_connection", fake_zhipu_mcp_connection)

    result = await service.doctor()

    assert result["ok"] is True
    assert result["primary_connection_test"]["status"] == "timeout"
    assert result["main_search_connection_tests"]["xai-responses"]["status"] == "timeout"
    assert result["main_search_connection_tests"]["openai-compatible"]["status"] == "ok"


@pytest.mark.asyncio
async def test_jina_doctor_reports_readerlm_without_key_as_config_error(monkeypatch):
    monkeypatch.setenv("JINA_RESPOND_WITH", "readerlm-v2")
    monkeypatch.delenv("JINA_API_KEY", raising=False)

    result = await service._test_jina_connection()

    assert result["status"] == "config_error"
    assert "JINA_API_KEY" in result["message"]


@pytest.mark.asyncio
async def test_call_jina_reader_decodes_provider_json(monkeypatch):
    class FakeJinaReaderProvider:
        def __init__(self, reader_api_url, api_key, respond_with, timeout):
            pass

        async def fetch(self, url):
            return json.dumps({"ok": True, "provider": "jina", "url": url, "content": "# Page"})

    monkeypatch.setattr(service, "JinaReaderProvider", FakeJinaReaderProvider)

    result = await service.call_jina_reader("https://example.com")

    assert result == {"ok": True, "provider": "jina", "url": "https://example.com", "content": "# Page"}


@pytest.mark.asyncio
async def test_zhipu_mcp_service_wrappers_decode_provider_json(monkeypatch):
    calls = []

    class FakeZhipuMCPProvider:
        def __init__(self, api_url, api_key, timeout, provider_id="zhipu-mcp"):
            calls.append(("init", provider_id, api_url, api_key, timeout))
            self.provider_id = provider_id

        async def web_search(self, query, count=5):
            calls.append(("web_search", query, count))
            return json.dumps({"ok": True, "provider": self.provider_id, "tool": "web_search_prime", "query": query})

        async def web_reader(self, url):
            calls.append(("web_reader", url))
            return json.dumps({"ok": True, "provider": self.provider_id, "tool": "webReader", "url": url, "content": "# Page"})

        async def search_doc(self, repo, query, max_results=5):
            calls.append(("search_doc", repo, query, max_results))
            return json.dumps({"ok": True, "provider": self.provider_id, "tool": "search_doc", "repo": repo})

        async def get_repo_structure(self, repo, ref=""):
            calls.append(("get_repo_structure", repo, ref))
            return json.dumps({"ok": True, "provider": self.provider_id, "tool": "get_repo_structure", "repo": repo})

        async def read_file(self, repo, path, ref=""):
            calls.append(("read_file", repo, path, ref))
            return json.dumps({"ok": True, "provider": self.provider_id, "tool": "read_file", "path": path})

    monkeypatch.setenv("ZHIPU_MCP_API_KEY", "zmcp-test-secret")
    monkeypatch.setenv("ZHIPU_MCP_TIMEOUT_SECONDS", "7")
    monkeypatch.setattr(service, "ZhipuMCPProvider", FakeZhipuMCPProvider)

    search = await service.zhipu_mcp_search("query", count=2)
    reader = await service.zhipu_mcp_reader("https://example.com")
    doc = await service.zhipu_mcp_search_doc("owner/repo", "install", max_results=3)
    tree = await service.zhipu_mcp_repo_structure("owner/repo", ref="main")
    file_data = await service.zhipu_mcp_read_file("owner/repo", "README.md", ref="main")

    assert search["tool"] == "web_search_prime"
    assert reader["content"] == "# Page"
    assert doc["tool"] == "search_doc"
    assert tree["tool"] == "get_repo_structure"
    assert file_data["path"] == "README.md"
    assert calls[0] == (
        "init",
        "zhipu-mcp",
        "https://open.bigmodel.cn/api/mcp/web_search_prime/mcp",
        "zmcp-test-secret",
        7.0,
    )


@pytest.mark.asyncio
async def test_tavily_doctor_connection_uses_configured_timeout(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test-secret")
    monkeypatch.setenv("TAVILY_API_URL", "https://tavily.example.com/api/tavily")
    monkeypatch.setenv("TAVILY_TIMEOUT_SECONDS", "45")
    seen = {}

    class FakeAsyncClient:
        def __init__(self, timeout, follow_redirects=False, verify=True):
            seen["timeout"] = timeout
            seen["follow_redirects"] = follow_redirects
            seen["verify"] = verify

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def post(self, url, headers, json):
            seen["url"] = url
            seen["json"] = json
            return httpx.Response(200, json={"results": []}, request=httpx.Request("POST", url))

    monkeypatch.setattr(service.httpx, "AsyncClient", FakeAsyncClient)

    result = await service._test_tavily_connection()

    assert result["status"] == "ok"
    assert seen["url"] == "https://tavily.example.com/api/tavily/search"
    assert seen["timeout"].connect == 6.0
    assert seen["timeout"].read == 45.0
    assert seen["timeout"].write == 10.0
    assert seen["follow_redirects"] is True
    assert seen["verify"] is True


@pytest.mark.asyncio
async def test_tavily_disabled_removes_capability_routes_and_blocks_network_boundaries(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test-secret")
    monkeypatch.setenv("TAVILY_ENABLED", "false")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")

    class NeverAsyncClient:
        def __init__(self, *args, **kwargs):
            raise AssertionError("Tavily disabled paths must not create an HTTP client")

    async def fake_primary_search(self, query, platform="", ctx=None):
        return "Answer. https://example.com/source"

    async def fake_primary_connection(api_url, api_key, model):
        return {"status": "ok", "message": "relay available"}

    monkeypatch.setattr(service.httpx, "AsyncClient", NeverAsyncClient)
    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fake_primary_search)
    monkeypatch.setattr(service, "_test_primary_connection", fake_primary_connection)

    capability_status = service.get_capability_status()
    plan = service.build_deep_research_plan("fetch https://example.com")
    channels = jev_search.available_channels(service, "fetch https://example.com", [])
    search_result = await service.search("provider control", extra_sources=1, validation="fast")
    fetch_result = await service.fetch("https://example.com")
    map_result = await service.map_site("https://example.com")
    doctor_result = await service._test_tavily_connection()
    smoke_result = await service.smoke("live")

    assert "tavily" not in capability_status["web_search"]["configured"]
    assert "tavily" not in capability_status["web_fetch"]["configured"]
    assert "tavily" not in service._research_fetch_order("https://example.com")
    assert search_result["ok"] is True
    assert not any(attempt["provider"] == "tavily" for attempt in search_result["provider_attempts"])
    assert await service.call_tavily_search("query") is None
    assert await service.call_tavily_extract("https://example.com") is None
    assert fetch_result["error_type"] == "config_error"
    assert map_result["error_type"] == "config_error"
    assert map_result["disabled"] is True
    assert doctor_result["status"] == "disabled"
    assert smoke_result["status"] == "healthy"
    assert "tavily" in smoke_result["skipped_cases"]
    assert "web fetch fallback chain" in smoke_result["skipped_cases"]


@pytest.mark.asyncio
async def test_tavily_disabled_keeps_firecrawl_in_the_same_fetch_capability(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test-secret")
    monkeypatch.setenv("TAVILY_ENABLED", "false")
    monkeypatch.setenv("FIRECRAWL_API_KEY", "firecrawl-test-secret")

    async def unexpected_tavily(url):
        raise AssertionError("disabled Tavily must not enter the fetch fallback")

    async def firecrawl_content(url, ctx=None):
        return "Firecrawl fallback content"

    monkeypatch.setattr(service, "call_tavily_extract", unexpected_tavily)
    monkeypatch.setattr(service, "call_firecrawl_scrape", firecrawl_content)

    result = await service.fetch("https://example.com")

    assert service.get_capability_status()["web_fetch"]["configured"] == ["firecrawl"]
    assert result["ok"] is True
    assert result["provider"] == "firecrawl"
    assert result["provider_attempts"][-1]["capability"] == "web_fetch"


@pytest.mark.asyncio
async def test_tavily_and_firecrawl_exceptions_are_error_attempts_while_empty_is_empty(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test-secret")
    monkeypatch.setenv("FIRECRAWL_API_KEY", "firecrawl-test-secret")

    async def rejected_tavily(query, max_results=6):
        raise service.ProviderCallError("auth_error", "Tavily credentials rejected")

    async def empty_firecrawl(query, limit=14):
        return None

    monkeypatch.setattr(service, "call_tavily_search", rejected_tavily)
    monkeypatch.setattr(service, "call_firecrawl_search", empty_firecrawl)

    result = await service.search("latest news")
    sources, attempts = result["sources"], result["provider_attempts"]

    assert sources == []
    assert [(attempt["provider"], attempt["status"], attempt["error_type"]) for attempt in attempts] == [
        ("tavily", "error", "auth_error"),
        ("firecrawl", "empty", ""),
    ]


@pytest.mark.asyncio
async def test_channel_failure_and_empty_fallback_are_recorded(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test")
    monkeypatch.setenv("FIRECRAWL_API_KEY", "firecrawl-test")
    async def fail(*args, **kwargs):
        raise service.ProviderCallError("rate_limited", "Tavily rate limited")
    async def empty(*args, **kwargs):
        return []
    monkeypatch.setattr(service, "call_tavily_search", fail)
    monkeypatch.setattr(service, "call_firecrawl_search", empty)
    result = await service.search("latest news")
    assert not result["ok"]
    assert [(a["provider"], a["status"]) for a in result["provider_attempts"]] == [("tavily", "error"), ("firecrawl", "empty")]
    assert result["error_type"] == "rate_limited"


@pytest.mark.asyncio
async def test_search_timeout_config_precedence_and_default(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")

    async def fake_primary_search(self, query, platform="", ctx=None):
        return "Answer. https://example.com/source"

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fake_primary_search)

    default_result = await service.search("default timeout", validation="fast")
    service.config_set("SMART_SEARCH_TIMEOUT_SECONDS", "210")
    configured_result = await service.search("configured timeout", validation="fast")
    monkeypatch.setenv("SMART_SEARCH_TIMEOUT_SECONDS", "240")
    environment_result = await service.search("environment timeout", validation="fast")
    override_result = await service.search("override timeout", validation="fast", timeout_seconds=420)

    assert default_result["timeout_seconds"] == 300
    assert configured_result["timeout_seconds"] == 210
    assert environment_result["timeout_seconds"] == 240
    assert override_result["timeout_seconds"] == 420
    assert all(result["ok"] is True for result in (default_result, configured_result, environment_result, override_result))


@pytest.mark.asyncio
async def test_search_rejects_non_positive_timeout_before_provider_work(monkeypatch):
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")

    async def should_not_run(self, query, platform="", ctx=None):
        raise AssertionError("provider should not run for an invalid timeout")

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", should_not_run)

    result = await service.search("invalid timeout", timeout_seconds=0)

    assert result["ok"] is False
    assert result["error_type"] == "parameter_error"
    assert "--timeout" in result["error"]


@pytest.mark.asyncio
async def test_jev_timeout_leaves_the_remaining_budget_for_local_search(monkeypatch):
    from smart_search.jev import JevClient
    monkeypatch.setenv("TYPESAFE_API_KEY", "jev-test")
    monkeypatch.setenv("SMART_SEARCH_JEV_TIMEOUT_SECONDS", "0.02")
    monkeypatch.setenv("EXA_API_KEY", "exa-test")
    async def slow(*args, **kwargs):
        await asyncio.sleep(1)
    async def search(*args, **kwargs):
        return {"ok": True, "results": [{"url": "https://example.com", "content": "Retrieved"}]}
    monkeypatch.setattr(JevClient, "_request", slow)
    monkeypatch.setattr(service, "exa_search", search)
    result = await service.search("find source", timeout_seconds=0.3)
    assert result["ok"]
    assert result["degraded"]
    assert result["timeout_phase"] == "selection"
    assert result["deadline_remaining_ms"] > 0


@pytest.mark.asyncio
async def test_normal_search_does_not_wait_for_unselected_extra_channels(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test")
    monkeypatch.setenv("FIRECRAWL_API_KEY", "firecrawl-test")
    async def answer(*args, **kwargs):
        return 'Primary answer.\n\nsources([{"url":"https://example.com/source"}])'
    async def forbidden(*args, **kwargs):
        raise AssertionError("no optional extra search")
    monkeypatch.setattr(service.XAIResponsesSearchProvider, "search", answer)
    monkeypatch.setattr(service, "call_firecrawl_search", forbidden)
    result = await service.search("general question", extra_sources=2, timeout_seconds=0.2)
    assert result["ok"]
    assert result["content"] == "Primary answer."
    assert result["timeout_phase"] == ""
    assert len(result["provider_attempts"]) == 1


@pytest.mark.asyncio
async def test_strict_keeps_partial_content_without_optional_work(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test")
    async def answer(*args, **kwargs):
        return "Generated content without citations."
    monkeypatch.setattr(service.XAIResponsesSearchProvider, "search", answer)
    result = await service.search("strict evidence", validation="strict", timeout_seconds=0.2)
    assert not result["ok"]
    assert result["content"] == ""
    assert not result["partial_success"]
    assert result["timeout_phase"] == ""


@pytest.mark.asyncio
async def test_terminal_main_deadline_preserves_phase_telemetry(monkeypatch):
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")

    async def slow_primary_search(self, query, platform="", ctx=None):
        await asyncio.sleep(1)
        return "late answer"

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", slow_primary_search)

    result = await service.search("terminal timeout", validation="fast", timeout_seconds=0.2)

    assert result["ok"] is False
    assert result["error_type"] == "timeout"
    assert result["timeout_phase"] == "retrieval"
    assert result["timed_out_phases"] == ["retrieval"]
    assert any(attempt["phase"] == "retrieval" and attempt["status"] == "timeout" for attempt in result["phase_attempts"])


@pytest.mark.asyncio
async def test_main_provider_timeout_keeps_remaining_budget_for_peer_failover(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test-secret")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")

    async def timeout_xai(self, query, platform="", ctx=None):
        raise asyncio.TimeoutError("xAI transport timeout")

    async def recover_openai(self, query, platform="", ctx=None):
        return 'Peer fallback answer.\n\nsources([{"url":"https://example.com/source"}])'

    monkeypatch.setattr(service.XAIResponsesSearchProvider, "search", timeout_xai)
    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", recover_openai)

    result = await service.search("peer timeout failover", validation="fast", timeout_seconds=5)

    assert result["ok"] is True
    assert result["content"] == "Peer fallback answer."
    assert [attempt["provider"] for attempt in result["provider_attempts"]] == ["xai-responses", "openai-compatible"]
    assert result["provider_attempts"][0]["error_type"] == "timeout"


@pytest.mark.asyncio
async def test_shared_search_cancels_children_when_search_is_cancelled(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test")
    started, cancelled = asyncio.Event(), asyncio.Event()
    async def hanging(*args, **kwargs):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()
    monkeypatch.setattr(service, "call_tavily_search", hanging)
    task = asyncio.create_task(service.search("latest news"))
    await started.wait()
    task.cancel()
    result = await task
    assert result["error_type"] == "cancelled"
    assert result["routing_decision"]["stop_reason"] == "cancelled"
    assert cancelled.is_set()


@pytest.mark.asyncio
async def test_failing_zhipu_is_skipped_on_the_next_run_instead_of_retried(monkeypatch):
    monkeypatch.setenv("ZHIPU_API_KEY", "zhipu-test-secret")
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test-secret")
    calls = {"zhipu": 0, "tavily": 0}

    async def failing_zhipu(query, count=10, **kwargs):
        calls["zhipu"] += 1
        return {"ok": False, "error_type": "auth_error", "error": "HTTP 401: invalid api key"}

    async def working_tavily(query, max_results=6):
        calls["tavily"] += 1
        return [{"title": "T", "url": "https://example.com/a", "content": "body"}]

    monkeypatch.setattr(service, "zhipu_search", failing_zhipu)
    monkeypatch.setattr(service, "call_tavily_search", working_tavily)

    first_attempts = (await service.search("latest news"))["provider_attempts"]
    second_attempts = (await service.search("latest news"))["provider_attempts"]

    assert [(item["provider"], item["status"]) for item in first_attempts] == [("zhipu", "error"), ("tavily", "ok")]
    assert [(item["provider"], item["status"]) for item in second_attempts] == [("zhipu", "skipped"), ("tavily", "ok")]
    # The dead channel is called once, not once per invocation.
    assert calls == {"zhipu": 1, "tavily": 2}
    assert second_attempts[0]["error_type"] == "auth_error"
    assert second_attempts[0]["provider_health"]["state"] == "cooldown"


@pytest.mark.asyncio
async def test_soft_failure_needs_two_runs_before_it_is_skipped(monkeypatch):
    monkeypatch.setenv("ZHIPU_API_KEY", "zhipu-test-secret")
    calls = {"n": 0}

    async def flaky_zhipu(query, count=10, **kwargs):
        calls["n"] += 1
        return {"ok": False, "error_type": "timeout", "error": "request timed out"}

    monkeypatch.setattr(service, "zhipu_search", flaky_zhipu)

    first = (await service.search("latest news"))["provider_attempts"]
    second = (await service.search("latest news"))["provider_attempts"]
    third = (await service.search("latest news"))["provider_attempts"]

    assert [item["status"] for item in first] == ["error"]
    assert [item["status"] for item in second] == ["error"]
    # Automatic selection respects cooldown until expiry or explicit reset.
    assert [item["status"] for item in third] == ["skipped"]
    assert third[0]["provider_health"]["state"] == "cooldown"
    assert calls["n"] == 2


@pytest.mark.asyncio
async def test_a_single_hard_failure_provider_is_not_probed_again(monkeypatch):
    monkeypatch.setenv("ZHIPU_API_KEY", "zhipu-test-secret")
    calls = {"n": 0}

    async def dead_zhipu(query, count=10, **kwargs):
        calls["n"] += 1
        return {"ok": False, "error_type": "auth_error", "error": "HTTP 401"}

    monkeypatch.setattr(service, "zhipu_search", dead_zhipu)

    await service.search("latest news")
    attempts = (await service.search("latest news"))["provider_attempts"]

    assert [item["status"] for item in attempts] == ["skipped"]
    assert calls["n"] == 1


@pytest.mark.asyncio
async def test_empty_results_never_open_a_cooldown(monkeypatch):
    monkeypatch.setenv("ZHIPU_API_KEY", "zhipu-test-secret")
    calls = {"n": 0}

    async def empty_zhipu(query, count=10, **kwargs):
        calls["n"] += 1
        return {"ok": True, "results": []}

    monkeypatch.setattr(service, "zhipu_search", empty_zhipu)

    for _ in range(3):
        attempts = (await service.search("latest news"))["provider_attempts"]
        assert [item["status"] for item in attempts] == ["empty"]
    assert calls["n"] == 3
    assert service.provider_health_status()["cooldown_providers"] == []


@pytest.mark.asyncio
async def test_recovered_provider_clears_its_own_cooldown(monkeypatch):
    monkeypatch.setenv("ZHIPU_API_KEY", "zhipu-test-secret")
    state = {"fail": True}

    async def recovering_zhipu(query, count=10, **kwargs):
        if state["fail"]:
            return {"ok": False, "error_type": "timeout", "error": "request timed out"}
        return {"ok": True, "results": [{"title": "T", "url": "https://example.com/a", "content": "body"}]}

    monkeypatch.setattr(service, "zhipu_search", recovering_zhipu)

    await service.search("latest news")
    await service.search("latest news")
    assert service.provider_health_status()["cooldown_providers"] == ["zhipu"]

    state["fail"] = False
    service.reset_provider_health(["zhipu"])
    result = await service.search("latest news")
    sources, attempts = result["sources"], result["provider_attempts"]

    assert sources
    assert [item["status"] for item in attempts] == ["ok"]
    assert service.provider_health_status()["cooldown_providers"] == []


@pytest.mark.asyncio
async def test_rekeying_a_provider_clears_its_cooldown(monkeypatch):
    monkeypatch.setenv("ZHIPU_API_KEY", "zhipu-old-secret")

    async def dead_zhipu(query, count=10, **kwargs):
        return {"ok": False, "error_type": "auth_error", "error": "HTTP 401"}

    monkeypatch.setattr(service, "zhipu_search", dead_zhipu)
    await service.search("latest news")
    assert (await service.search("latest news"))["provider_attempts"][0]["status"] == "skipped"

    monkeypatch.setenv("ZHIPU_API_KEY", "zhipu-new-secret")

    assert (await service.search("latest news"))["provider_attempts"][0]["status"] == "error"


@pytest.mark.asyncio
async def test_search_reports_one_notice_per_degraded_provider(monkeypatch):
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example.com/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "relay-test-secret")
    monkeypatch.setenv("ZHIPU_API_KEY", "zhipu-test-secret")
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test")

    async def fake_primary_search(self, query, platform="", ctx=None):
        return "Answer."

    async def tavily(*args, **kwargs):
        return [{"url": "https://example.com", "content": "Fallback source"}]

    async def dead_zhipu(query, count=10, **kwargs):
        return {"ok": False, "error_type": "auth_error", "error": "HTTP 401: invalid api key"}

    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", fake_primary_search)
    monkeypatch.setattr(service, "zhipu_search", dead_zhipu)
    monkeypatch.setattr(service, "call_tavily_search", tavily)

    first = await service.search("最新消息", validation="balanced")
    second = await service.search("最新消息", validation="balanced")

    assert first["ok"] is True
    assert [notice["provider"] for notice in first["provider_notices"]] == ["zhipu"]
    assert first["provider_notices"][0]["status"] == "cooldown"
    assert second["provider_notices"][0]["error_type"] == "auth_error"
    assert second["provider_notices"][0]["cooldown_remaining_seconds"] > 0


@pytest.mark.asyncio
async def test_cooldown_can_be_disabled_by_config(monkeypatch):
    monkeypatch.setenv("ZHIPU_API_KEY", "zhipu-test-secret")
    monkeypatch.setenv("SMART_SEARCH_PROVIDER_COOLDOWN_SECONDS", "0")
    calls = {"n": 0}

    async def dead_zhipu(query, count=10, **kwargs):
        calls["n"] += 1
        return {"ok": False, "error_type": "auth_error", "error": "HTTP 401"}

    monkeypatch.setattr(service, "zhipu_search", dead_zhipu)

    for _ in range(3):
        attempts = (await service.search("latest news"))["provider_attempts"]
        assert [item["status"] for item in attempts] == ["error"]
    assert calls["n"] == 3


@pytest.mark.asyncio
async def test_fetch_reports_the_remembered_failure_when_every_provider_is_cooling(monkeypatch):
    monkeypatch.setenv("JINA_API_KEY", "jina-test-secret")

    async def dead_jina(url):
        return {"ok": False, "error_type": "auth_error", "error": "HTTP 401: invalid api key"}

    monkeypatch.setattr(service, "jina_fetch", dead_jina)

    first = await service.fetch("https://example.com/a")
    second = await service.fetch("https://example.com/a")

    assert first["error_type"] == "auth_error"
    assert second["ok"] is False
    assert second["error_type"] == "auth_error"
    assert "invalid api key" in second["error"]
    assert second["provider_attempts"][0]["status"] == "skipped"
    assert [notice["provider"] for notice in second["provider_notices"]] == ["jina"]


def test_reset_provider_health_rejects_unknown_providers():
    assert service.reset_provider_health(["nope"])["error_type"] == "parameter_error"
    assert service.reset_provider_health(["zhipu"])["ok"] is True


def test_provider_cooldown_config_rejects_invalid_persisted_values(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)

    for value in ("-1", "nan", "inf", "not-a-number"):
        result = service.config_set("SMART_SEARCH_PROVIDER_COOLDOWN_SECONDS", value)
        assert result["ok"] is False
        assert result["error_type"] == "parameter_error"

    for value in ("0", "-1", "1.5", "not-a-number"):
        result = service.config_set("SMART_SEARCH_PROVIDER_FAILURE_THRESHOLD", value)
        assert result["ok"] is False
        assert result["error_type"] == "parameter_error"

    saved = service.config.get_saved_config(masked=False)
    assert "SMART_SEARCH_PROVIDER_COOLDOWN_SECONDS" not in saved
    assert "SMART_SEARCH_PROVIDER_FAILURE_THRESHOLD" not in saved

    assert service.config_set("SMART_SEARCH_PROVIDER_COOLDOWN_SECONDS", "0")["ok"] is True
    assert service.config.provider_cooldown_seconds == 0.0
    assert service.config_set("SMART_SEARCH_PROVIDER_FAILURE_THRESHOLD", "3")["ok"] is True
    assert service.config.provider_failure_threshold == 3


def test_provider_cooldown_defaults_are_reported_in_config_info(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)

    info = service.config.get_config_info()

    assert info["SMART_SEARCH_TIMEOUT_SECONDS"] == 300.0
    assert info["SMART_SEARCH_PROVIDER_COOLDOWN_SECONDS"] == 900.0
    assert info["SMART_SEARCH_PROVIDER_FAILURE_THRESHOLD"] == 2
    assert info["config_parameter_errors"] == []


def test_invalid_provider_cooldown_env_is_reported_not_raised(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("SMART_SEARCH_PROVIDER_COOLDOWN_SECONDS", "soon")

    info = service.config.get_config_info()

    assert any("SMART_SEARCH_PROVIDER_COOLDOWN_SECONDS" in error for error in info["config_parameter_errors"])
    assert info["config_status"].startswith("config_error")




@pytest.mark.asyncio
async def test_main_search_shares_its_deadline_with_the_xai_provider(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("XAI_API_KEY", "xai-test-secret")
    seen = {}

    async def fake_xai_search(self, query, platform="", ctx=None):
        seen["deadline"] = self._search_deadline_monotonic
        seen["read_timeout"] = self._request_timeout().read
        return "Answer. https://example.com/source"

    monkeypatch.setattr(service.XAIResponsesSearchProvider, "search", fake_xai_search)

    result = await service.search("deadline sharing", validation="fast", timeout_seconds=280)

    assert result["ok"] is True
    assert seen["deadline"] is not None
    # The provider gets the whole remaining budget rather than a fixed 120s read.
    assert seen["read_timeout"] > 240.0


@pytest.mark.asyncio
async def test_diagnose_separates_connectivity_from_citation_only_web_answer(monkeypatch, tmp_path):
    _reset_config(monkeypatch, tmp_path)
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_URL", "https://relay.example/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "diagnosis-private-key")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_MODE", "responses")
    monkeypatch.setenv("OPENAI_COMPATIBLE_TOOLS", "web_search")

    async def connected(*args, **kwargs):
        return {"status": "ok", "message": "HTTP 200", "has_content": True}

    async def models(*args):
        return []

    async def answer_with_url(self, query, **kwargs):
        return "The current release is listed here: https://www.python.org/downloads/"

    monkeypatch.setattr(service, "_test_openai_compatible_primary", connected)
    monkeypatch.setattr(service, "_probe_openai_compatible_search_shape", connected)
    monkeypatch.setattr(service, "fetch_available_models", models)
    monkeypatch.setattr(service.OpenAICompatibleSearchProvider, "search", answer_with_url)
    report = await service.diagnose_openai_compatible()
    assert report["ok"] is True and report["web_search_capable"] is False
    assert report["web_search_verified"] is False and report["web_search_source_count"] == 1
    assert "OPENAI_COMPATIBLE_REQUIRE_WEB_SEARCH=true" in report["recommendation"]
    assert "diagnosis-private-key" not in json.dumps(report)
    from smart_search.i18n import use_language
    with use_language("en"):
        rendered = cli._format_diagnose_markdown(report)
        assert "Completed web_search_call observed:" in rendered
        assert "Web probe source count: 1" in rendered


@pytest.mark.asyncio
async def test_connection_probe_does_not_claim_to_have_searched(monkeypatch):
    async def connected(*args, **kwargs):
        return {"status": "ok", "message": "HTTP 200"}

    monkeypatch.setattr(service, "_test_main_provider_connection", connected)
    result = await service._safe_test_main_provider_connection({
        "mode": "responses", "provider": "openai-compatible", "tools": ["web_search"],
    })
    assert result["status"] == "ok" and result["web_search_verified"] is None
    assert "diagnose openai-compatible" in result["message"]
