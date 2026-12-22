"""Presentation metadata for every supported config key.

The config layer stores a flat set of key names with no grouping, labels, types or
descriptions, and the only human-readable label table lives inside the interactive
setup wizard's prompt list, which covers 50 of them. That is workable for a CLI that
asks one question at a time and hopeless for a page that has to show the whole
surface at once without burying the reader.

This module is deliberately additive. ``Config._CONFIG_KEYS`` stays authoritative for
which keys exist, and each getter's inline literal stays authoritative for what a key
defaults to; ``ConfigField.default`` mirrors it for display only. A test asserts the
active key sets match; retired compatibility keys remain stored but have no controls.

Nothing here imports ``service``: provider ids are plain strings, checked against
``service.provider_profiles()`` by a test rather than by an import, so the lowest
config layer never gains a dependency on the highest.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .config import Config
from .jev import JEV_DEFAULTS


TIERS = ("essential", "enhancement", "advanced")
KINDS = ("secret", "url", "text", "int", "float", "enum", "bool", "csv")


@dataclass(frozen=True)
class Section:
    """One sidebar entry."""

    id: str
    order: int
    label_zh: str
    label_en: str
    blurb_zh: str
    blurb_en: str


@dataclass(frozen=True)
class ConfigField:
    """One editable config key, as the page needs to render it."""

    key: str
    section: str
    tier: str
    kind: str
    label_zh: str
    label_en: str
    help_zh: str = ""
    help_en: str = ""
    default: str = ""
    choices: tuple[str, ...] = ()
    provider: str = ""
    capabilities: tuple[str, ...] = ()
    placeholder: str = ""
    # Where to get this credential, and where the provider documents it. Both are
    # copied from the README's provider table; a test asserts they still match it,
    # so neither can drift or be invented.
    key_url: str = ""
    docs_url: str = ""
    provider_toggle: bool = False


SECTIONS: tuple[Section, ...] = (
    Section(
        id="status",
        order=1,
        label_zh="概览",
        label_en="Overview",
        blurb_zh="现在生效的配置、能力是否齐全、哪个服务商在冷却。",
        blurb_en="What is in effect, whether the minimum profile is met, and which providers are cooling down.",
    ),
    Section(
        id="getting_started",
        order=2,
        label_zh="开始配置",
        label_en="Start here",
        blurb_zh="配置任一检索渠道即可开始。深入搜索建议再配置网页读取；Jev 在意图路由页设置。",
        blurb_en="Start with one retrieval channel. Add page reading for research; configure Jev on the routing page.",
    ),
    Section(
        id="providers",
        order=3,
        label_zh="数据源",
        label_en="Providers",
        blurb_zh="每张卡片一个服务商。填好 key 之后点「测试」，就知道它现在还能不能用。",
        blurb_en="One card per provider. Fill in a key, then hit Test to find out whether it still works.",
    ),
    Section(
        id="routing",
        order=4,
        label_zh="意图路由",
        label_en="Intent routing",
        blurb_zh="普通搜索选路一次；深入搜索按证据缺口继续。未配置 Jev 时使用本地路由。",
        blurb_en="Ordinary search selects once; research follows evidence gaps. Without Jev, routing stays local.",
    ),
    Section(
        id="reliability",
        order=5,
        label_zh="超时与兜底",
        label_en="Timeouts and fallback",
        blurb_zh="等多久、失败之后怎么办、冷却多长时间。默认值适合大多数人。",
        blurb_en="How long to wait, what happens after a failure, how long a dead provider stays out. The defaults suit most people.",
    ),
    Section(
        id="diagnostics",
        order=6,
        label_zh="日志与调试",
        label_en="Logging and debugging",
        blurb_zh="出问题的时候才需要动这里。",
        blurb_en="Only worth touching when something is wrong.",
    ),
    Section(
        id="tryit",
        order=8,
        label_zh="试跑一条",
        label_en="Try it",
        blurb_zh="route 免费预览可用能力；这里的真实搜索只运行一轮。深入搜索请在 App 中选择在线研究，或使用 CLI 的 research 命令。",
        blurb_en="route previews available capabilities for free; a real search here runs once. For deeper research, choose Online research in the App or use the CLI research command.",
    ),
    Section(
        id="skills",
        order=7,
        label_zh="Skill 安装",
        label_en="Skill install",
        blurb_zh="把 smart-search 的用法装进你的 AI 工具，它才知道有这个命令。",
        blurb_en="Installs the smart-search skill into your AI tools so they know the command exists.",
    ),
)


def _f(**kwargs: Any) -> ConfigField:
    return ConfigField(**kwargs)


CONFIG_FIELDS: tuple[ConfigField, ...] = (
    # ---- getting_started: main_search -------------------------------------
    _f(key="XAI_API_KEY", section="getting_started", tier="essential", kind="secret",
       label_zh="xAI API Key", label_en="xAI API key",
       help_zh="用 xAI 做主搜索时填这个。和下面的 OpenAI 兼容接口二选一即可。",
       help_en="Fill this to use xAI for main search. Either this or the OpenAI-compatible block below is enough.",
       provider="xai-responses", capabilities=("main_search",), placeholder="xai-...",
       key_url="https://console.x.ai/team/default/api-keys",
       docs_url="https://docs.x.ai/docs"),
    _f(key="XAI_API_URL", section="getting_started", tier="advanced", kind="url",
       label_zh="xAI API 地址", label_en="xAI Responses API URL",
       help_zh="用官方地址就别动。走代理或中转时才改。",
       help_en="Leave it alone unless you go through a proxy or relay.",
       default="https://api.x.ai/v1", provider="xai-responses", capabilities=("main_search",)),
    _f(key="XAI_MODEL", section="getting_started", tier="advanced", kind="text",
       label_zh="xAI 模型", label_en="xAI Responses model",
       help_zh="留空用默认模型。", help_en="Leave empty for the default model.",
       default=Config._DEFAULT_MODEL, provider="xai-responses", capabilities=("main_search",)),
    _f(key="XAI_TOOLS", section="getting_started", tier="advanced", kind="csv",
       label_zh="xAI 联网工具", label_en="xAI Responses tools",
       help_zh="逗号分隔。可选 web_search 和 x_search。",
       help_en="Comma separated. web_search and x_search are the supported values.",
       default=Config._DEFAULT_XAI_TOOLS, choices=tuple(sorted(Config._ALLOWED_XAI_TOOLS)),
       provider="xai-responses", capabilities=("main_search",)),
    _f(key="XAI_REASONING_EFFORT", section="getting_started", tier="advanced", kind="text",
       label_zh="xAI 推理强度", label_en="xAI reasoning effort",
       help_zh="允许值 none / low / medium / high / xhigh，取决于模型（例如 xhigh 需要 grok-4.6 及以上，none 只有 grok-4.3 等可关闭推理的模型支持）；留空表示不发送 reasoning.effort。",
       help_en="Allowed values: none / low / medium / high / xhigh, depending on the model (for example, xhigh needs grok-4.6 or later, and none only works on models that can turn reasoning off, such as grok-4.3); leave empty to omit reasoning.effort.",
       provider="xai-responses", capabilities=("main_search",)),
    _f(key="XAI_STREAM", section="getting_started", tier="advanced", kind="bool",
       label_zh="xAI 流式返回", label_en="xAI stream responses",
       help_zh="开启后普通搜索和深入搜索的 xAI 请求都用 stream=true；命令行 --stream / --no-stream 可单次覆盖。流式失败不会改用非流式重试。",
       help_en="When on, xAI requests in search and research use stream=true; --stream / --no-stream overrides a single run. A failed stream is not retried without streaming.",
       default="false", provider="xai-responses", capabilities=("main_search",)),
    _f(key="OPENAI_COMPATIBLE_API_URL", section="getting_started", tier="essential", kind="url",
       label_zh="OpenAI 兼容接口地址", label_en="OpenAI-compatible API URL",
       help_zh="任何兼容 OpenAI 协议的服务都行。要和下面的 key 一起填才算配好。",
       help_en="Any OpenAI-protocol service works. Counts as configured only together with the key below.",
       provider="openai-compatible", capabilities=("main_search",),
       placeholder="https://api.example.com/v1"),
    _f(key="OPENAI_COMPATIBLE_API_KEY", section="getting_started", tier="essential", kind="secret",
       label_zh="OpenAI 兼容接口 Key", label_en="OpenAI-compatible API key",
       help_zh="下面的链接是 OpenAI 官方的。用中转或第三方服务的话，key 去对应服务商那里拿。",
       help_en="The link below is OpenAI's own. Using a relay or another provider? Get the key from them instead.",
       provider="openai-compatible", capabilities=("main_search",), placeholder="sk-...",
       key_url="https://platform.openai.com/api-keys",
       docs_url="https://platform.openai.com/docs"),
    _f(key="OPENAI_COMPATIBLE_MODEL", section="getting_started", tier="essential", kind="text",
       placeholder="your-model-name",
       label_zh="模型名", label_en="OpenAI-compatible model",
       help_zh="按服务商文档填，例如 gpt-4o、deepseek-chat。",
       help_en="Whatever your provider documents, e.g. gpt-4o or deepseek-chat.",
       provider="openai-compatible", capabilities=("main_search",)),
    _f(key="OPENAI_COMPATIBLE_FALLBACK_MODELS", section="getting_started", tier="advanced", kind="csv",
       label_zh="备用模型", label_en="Fallback models",
       help_zh="逗号分隔。主模型不可用时按顺序往下试。",
       help_en="Comma separated. Tried in order when the main model is unavailable.",
       provider="openai-compatible", capabilities=("main_search",)),
    _f(key="OPENAI_COMPATIBLE_API_MODE", section="getting_started", tier="advanced", kind="enum",
       label_zh="接口模式", label_en="API mode",
       help_zh="大多数服务用 chat-completions。要让 gpt-6.1-sol 这类只在 Responses 里联网的模型搜索，选 responses，再在下面的联网工具填 web_search。",
       help_en="Most services want chat-completions. For models such as gpt-6.1-sol that only search through Responses, choose responses and set the tools below to web_search.",
       default=Config._DEFAULT_OPENAI_COMPATIBLE_API_MODE,
       choices=tuple(sorted(Config._ALLOWED_OPENAI_COMPATIBLE_API_MODES)),
       provider="openai-compatible", capabilities=("main_search",)),
    # A plain text field on purpose, with no `choices`: the Windows App draws any field with choices as a closed
    # dropdown, preselects the first choice when the saved value is not one of them (an empty value never is),
    # and counts that preselection as "unchanged". Empty could not be shown and web_search could not be saved.
    _f(key="OPENAI_COMPATIBLE_TOOLS", section="getting_started", tier="advanced", kind="csv",
       label_zh="联网工具", label_en="Responses tools",
       help_zh="留空表示不发送工具。只在接口模式为 responses 时可用，只随搜索请求发送。用 OpenAI 官方 key 跑 gpt-6.1-sol 这类模型要联网，填 web_search；中转站只认旧名时填 web_search_preview；模型自带搜索（如 gpt-5-search-api）保持留空。",
       help_en="Leave empty to send no tool. Only with API mode responses, and sent with search requests only. Enter web_search to let models such as gpt-6.1-sol search with an official OpenAI key; enter web_search_preview for relays that only know the older name; keep it empty for models that search on their own, such as gpt-5-search-api.",
       placeholder="web_search",
       provider="openai-compatible", capabilities=("main_search",)),
    _f(key="OPENAI_COMPATIBLE_REQUIRE_WEB_SEARCH", section="getting_started", tier="advanced", kind="bool",
       label_zh="强制核验联网", label_en="Require verified web search",
       help_zh="默认关闭：搜索请求带上联网工具但不强制调用，回答照常接受，尝试记录里的 web_search_verified 标出是否看到了完成的 web_search 调用。开启后请求加 tool_choice=required，没有完成的调用就报 quality_error。需要接口模式为 responses 且联网工具填了 web_search 或 web_search_preview；中转站不接受 tool_choice 时会返回 400/422，请保持关闭。",
       help_en="Off by default: search requests carry the tools without forcing them, answers are accepted as before, and web_search_verified in the attempt record shows whether a completed web_search call was seen. On, requests add tool_choice=required and an answer without a completed call is a quality_error. Needs API mode responses and the tools above set to web_search or web_search_preview; keep it off for relays that answer tool_choice with 400/422.",
       default="false", provider="openai-compatible", capabilities=("main_search",)),
    _f(key="OPENAI_COMPATIBLE_STREAM", section="getting_started", tier="advanced", kind="bool",
       label_zh="流式返回", label_en="Stream responses",
       help_zh="部分服务只在流式下才肯长时间思考。", help_en="Some services only think for long under streaming.",
       default="false", provider="openai-compatible", capabilities=("main_search",)),

    # ---- providers: Exa ----------------------------------------------------
    _f(key="EXA_API_KEY", section="providers", tier="essential", kind="secret",
       label_zh="Exa API Key", label_en="Exa API key",
       help_zh="文档检索能力的两个选项之一。", help_en="One of the two options for docs search.",
       provider="exa", capabilities=("docs_search",),
       key_url="https://dashboard.exa.ai/api-keys",
       docs_url="https://docs.exa.ai/"),
    _f(key="EXA_BASE_URL", section="providers", tier="advanced", kind="url",
       help_zh="Exa 服务的基础地址；默认使用官方服务。不要附加 /search。",
       help_en="Base URL for Exa. Keep the official default unless using a relay; omit /search.",
       label_zh="Exa 地址", label_en="Exa base URL", default="https://api.exa.ai",
       provider="exa", capabilities=("docs_search",)),
    _f(key="EXA_TIMEOUT_SECONDS", section="providers", tier="advanced", kind="float",
       help_zh="等待此服务单次响应的最长秒数；超时会返回错误或按当前策略兜底，通常保留默认值。",
       help_en="Maximum seconds to wait for one response from this service. A timeout returns an error or uses the configured fallback; normally leave the default.",
       label_zh="Exa 超时（秒）", label_en="Exa timeout (seconds)", default="30",
       provider="exa", capabilities=("docs_search",)),

    # ---- providers: Context7 ----------------------------------------------
    _f(key="CONTEXT7_API_KEY", section="providers", tier="essential", kind="secret",
       label_zh="Context7 API Key", label_en="Context7 API key",
       help_zh="查开源库文档用。文档检索能力的另一个选项。不填 key 时 context7-library / context7-docs 仍可匿名使用，限额较低；自动路由只在填了 key 时使用 Context7。",
       help_en="Looks up open-source library docs. The other docs-search option. Without a key, context7-library and context7-docs still work anonymously at a lower rate limit; automatic routing uses Context7 only when a key is set.",
       provider="context7", capabilities=("docs_search",),
       key_url="https://context7.com/",
       docs_url="https://context7.com/docs"),
    _f(key="CONTEXT7_BASE_URL", section="providers", tier="advanced", kind="url",
       help_zh="Context7 服务基础地址；程序会补全库搜索和文档接口路径。",
       help_en="Context7 base URL. Library-search and documentation paths are added automatically.",
       label_zh="Context7 地址", label_en="Context7 base URL", default="https://context7.com",
       provider="context7", capabilities=("docs_search",)),
    _f(key="CONTEXT7_TIMEOUT_SECONDS", section="providers", tier="advanced", kind="float",
       help_zh="等待此服务单次响应的最长秒数；超时会返回错误或按当前策略兜底，通常保留默认值。",
       help_en="Maximum seconds to wait for one response from this service. A timeout returns an error or uses the configured fallback; normally leave the default.",
       label_zh="Context7 超时（秒）", label_en="Context7 timeout (seconds)", default="30",
       provider="context7", capabilities=("docs_search",)),

    # ---- providers: Zhipu web search --------------------------------------
    _f(key="ZHIPU_API_KEY", section="providers", tier="enhancement", kind="secret",
       label_zh="智谱 API Key", label_en="Zhipu API key",
       help_zh="国内时效内容搜得比较好。属于可选增强，不配也能跑。",
       help_en="Good at recent Chinese-language content. Optional; things run without it.",
       provider="zhipu", capabilities=("web_search",),
       key_url="https://open.bigmodel.cn/usercenter/apikeys",
       docs_url="https://docs.bigmodel.cn/cn/guide/tools/web-search"),
    _f(key="ZHIPU_API_URL", section="providers", tier="advanced", kind="url",
       help_zh="智谱联网搜索基础地址；保留 /api，程序会补全搜索接口路径。",
       help_en="Base URL for Zhipu web search. Keep /api; the search endpoint is added automatically.",
       label_zh="智谱搜索地址", label_en="Zhipu Web Search API URL",
       default="https://open.bigmodel.cn/api", provider="zhipu", capabilities=("web_search",)),
    _f(key="ZHIPU_SEARCH_ENGINE", section="providers", tier="advanced", kind="text",
       label_zh="智谱搜索服务", label_en="Zhipu search service",
       help_zh="search_std / search_pro / search_pro_sogou / search_pro_quark，或自定义。",
       help_en="search_std, search_pro, search_pro_sogou, search_pro_quark, or a custom one.",
       default="search_std", provider="zhipu", capabilities=("web_search",)),
    _f(key="ZHIPU_TIMEOUT_SECONDS", section="providers", tier="advanced", kind="float",
       help_zh="等待此服务单次响应的最长秒数；超时会返回错误或按当前策略兜底，通常保留默认值。",
       help_en="Maximum seconds to wait for one response from this service. A timeout returns an error or uses the configured fallback; normally leave the default.",
       label_zh="智谱超时（秒）", label_en="Zhipu timeout (seconds)", default="30",
       provider="zhipu", capabilities=("web_search",)),

    # ---- providers: Zhipu Coding Plan MCP ---------------------------------
    _f(key="ZHIPU_MCP_API_KEY", section="providers", tier="essential", kind="secret",
       label_zh="智谱 Coding Plan MCP Key", label_en="Zhipu Coding Plan MCP API key",
       help_zh="一个 key 同时提供搜索和网页抓取，抓取那一路可以满足最低配置。",
       help_en="One key serves both search and page fetching; the reader side satisfies the minimum profile.",
       provider="zhipu-mcp", capabilities=("web_search", "web_fetch"),
       key_url="https://open.bigmodel.cn/usercenter/apikeys",
       docs_url="https://docs.bigmodel.cn/cn/coding-plan/mcp/search-mcp-server"),
    _f(key="ZHIPU_MCP_SEARCH_API_URL", section="providers", tier="advanced", kind="url",
       help_zh="智谱 Coding Plan 对应服务的完整 MCP 接口地址；保留末尾 /mcp，不要填官网首页。",
       help_en="Full MCP endpoint for this Zhipu Coding Plan service. Keep the trailing /mcp; do not enter the website home page.",
       label_zh="智谱 MCP 搜索地址", label_en="Zhipu Coding Plan search MCP URL",
       default="https://open.bigmodel.cn/api/mcp/web_search_prime/mcp",
       provider="zhipu-mcp", capabilities=("web_search",)),
    _f(key="ZHIPU_MCP_READER_API_URL", section="providers", tier="advanced", kind="url",
       help_zh="智谱 Coding Plan 对应服务的完整 MCP 接口地址；保留末尾 /mcp，不要填官网首页。",
       help_en="Full MCP endpoint for this Zhipu Coding Plan service. Keep the trailing /mcp; do not enter the website home page.",
       label_zh="智谱 MCP 阅读地址", label_en="Zhipu Coding Plan reader MCP URL",
       default="https://open.bigmodel.cn/api/mcp/web_reader/mcp",
       provider="zhipu-mcp-reader", capabilities=("web_fetch",),
       docs_url="https://docs.bigmodel.cn/cn/coding-plan/mcp/reader-mcp-server"),
    _f(key="ZHIPU_MCP_ZREAD_API_URL", section="providers", tier="advanced", kind="url",
       help_zh="智谱 Coding Plan 对应服务的完整 MCP 接口地址；保留末尾 /mcp，不要填官网首页。",
       help_en="Full MCP endpoint for this Zhipu Coding Plan service. Keep the trailing /mcp; do not enter the website home page.",
       label_zh="智谱 MCP zread 地址", label_en="Zhipu Coding Plan zread MCP URL",
       default="https://open.bigmodel.cn/api/mcp/zread/mcp",
       provider="zhipu-mcp", capabilities=("docs_search",),
       docs_url="https://docs.bigmodel.cn/cn/coding-plan/mcp/zread-mcp-server"),
    _f(key="ZHIPU_MCP_TIMEOUT_SECONDS", section="providers", tier="advanced", kind="float",
       help_zh="等待此服务单次响应的最长秒数；超时会返回错误或按当前策略兜底，通常保留默认值。",
       help_en="Maximum seconds to wait for one response from this service. A timeout returns an error or uses the configured fallback; normally leave the default.",
       label_zh="智谱 MCP 超时（秒）", label_en="Zhipu Coding Plan MCP timeout (seconds)", default="30",
       provider="zhipu-mcp", capabilities=("web_search", "web_fetch")),

    # ---- providers: Jina ---------------------------------------------------
    _f(key="JINA_API_KEY", section="providers", tier="essential", kind="secret",
       label_zh="Jina API Key", label_en="Jina API key",
       help_zh="把网页转成干净正文。注意没有 key 的匿名模式不算满足最低配置。",
       help_en="Turns a page into clean text. Anonymous use does not satisfy the minimum profile.",
       provider="jina", capabilities=("web_fetch",),
       key_url="https://jina.ai/",
       docs_url="https://jina.ai/reader/"),
    _f(key="JINA_READER_API_URL", section="providers", tier="advanced", kind="url",
       help_zh="Jina Reader 的服务地址；程序会在后面附加要读取的网页 URL。",
       help_en="Jina Reader service URL. The target page URL is appended automatically.",
       label_zh="Jina Reader 地址", label_en="Jina Reader API URL", default="https://r.jina.ai",
       provider="jina", capabilities=("web_fetch",)),
    _f(key="JINA_RESPOND_WITH", section="providers", tier="advanced", kind="text",
       label_zh="Jina 返回模式", label_en="Jina respond-with mode",
       help_zh="可留空。例如 readerlm-v2。", help_en="Optional, e.g. readerlm-v2.",
       provider="jina", capabilities=("web_fetch",)),
    _f(key="JINA_TIMEOUT_SECONDS", section="providers", tier="advanced", kind="float",
       help_zh="等待此服务单次响应的最长秒数；超时会返回错误或按当前策略兜底，通常保留默认值。",
       help_en="Maximum seconds to wait for one response from this service. A timeout returns an error or uses the configured fallback; normally leave the default.",
       label_zh="Jina 超时（秒）", label_en="Jina timeout (seconds)", default="30",
       provider="jina", capabilities=("web_fetch",)),

    # ---- providers: Tavily -------------------------------------------------
    _f(key="TAVILY_API_KEY", section="providers", tier="essential", kind="secret",
       label_zh="Tavily API Key", label_en="Tavily API key",
       help_zh="搜索和抓取都能做，一个 key 顶两类能力。",
       help_en="Does both search and fetching, so one key covers two capabilities.",
       provider="tavily", capabilities=("web_search", "web_fetch", "site_map"),
       key_url="https://app.tavily.com/home",
       docs_url="https://docs.tavily.com/"),
    _f(key="TAVILY_API_URL", section="providers", tier="advanced", kind="url",
       help_zh="Tavily 服务基础地址。使用官方服务时保留默认值，仅使用转发服务时修改。",
       help_en="Tavily base URL. Keep the default for the official service; change only for a relay.",
       label_zh="Tavily 地址", label_en="Tavily API URL", default="https://api.tavily.com",
       provider="tavily", capabilities=("web_search", "web_fetch")),
    _f(key="TAVILY_ENABLED", section="providers", tier="advanced", kind="bool",
       label_zh="启用服务商", label_en="Enable provider",
       help_zh="禁用后保留配置，不再发起请求。保存更改后生效。",
       help_en="Disabling keeps the configuration and stops requests. Takes effect after saving changes.",
       default="true", provider="tavily", capabilities=("web_search", "web_fetch"), provider_toggle=True),
    _f(key="TAVILY_TIMEOUT_SECONDS", section="providers", tier="advanced", kind="float",
       help_zh="等待此服务单次响应的最长秒数；超时会返回错误或按当前策略兜底，通常保留默认值。",
       help_en="Maximum seconds to wait for one response from this service. A timeout returns an error or uses the configured fallback; normally leave the default.",
       label_zh="Tavily 超时（秒）", label_en="Tavily timeout (seconds)", default="30",
       provider="tavily", capabilities=("web_search", "web_fetch")),

    # ---- providers: Firecrawl ---------------------------------------------
    _f(key="FIRECRAWL_API_KEY", section="providers", tier="enhancement", kind="secret",
       label_zh="Firecrawl API Key", label_en="Firecrawl API key",
       help_zh="可选的搜索与抓取渠道。当前仅检查 Key 是否填写，不验证凭据或接口可用性。",
       help_en="Optional search and fetch provider. The current check only confirms a key is present, not credential or API availability.",
       provider="firecrawl", capabilities=("web_fetch", "web_search"),
       key_url="https://www.firecrawl.dev/app/api-keys",
       docs_url="https://docs.firecrawl.dev/"),
    _f(key="FIRECRAWL_API_URL", section="providers", tier="advanced", kind="url",
       help_zh="Firecrawl 服务基础地址，包含版本路径 /v2；使用官方服务时保留默认值。",
       help_en="Firecrawl base URL including /v2. Keep the default for the official service.",
       label_zh="Firecrawl 地址", label_en="Firecrawl API URL", default="https://api.firecrawl.dev/v2",
       provider="firecrawl", capabilities=("web_fetch", "web_search")),

    # ---- providers: TinyFish ----------------------------------------------
    _f(key="TINYFISH_API_KEY", section="providers", tier="enhancement", kind="secret",
       label_zh="TinyFish API Key", label_en="TinyFish API key",
       help_zh="一个 Key 支持搜索和网页抓取。测试会各发起一次真实请求。",
       help_en="One key enables search and page fetching. Testing makes one real request for each capability.",
       provider="tinyfish", capabilities=("web_search", "web_fetch"),
       key_url="https://agent.tinyfish.ai/api-keys", docs_url="https://docs.tinyfish.ai/"),
    _f(key="TINYFISH_SEARCH_API_URL", section="providers", tier="advanced", kind="url",
       help_zh="TinyFish 搜索服务地址，与网页抓取地址不同；通常无需修改。",
       help_en="TinyFish search service URL, separate from its page-fetching service. Usually unchanged.",
       label_zh="TinyFish 搜索地址", label_en="TinyFish search URL",
       default="https://api.search.tinyfish.ai", provider="tinyfish", capabilities=("web_search",)),
    _f(key="TINYFISH_FETCH_API_URL", section="providers", tier="advanced", kind="url",
       help_zh="TinyFish 网页抓取服务地址，与搜索地址不同；通常无需修改。",
       help_en="TinyFish page-fetching service URL, separate from search. Usually unchanged.",
       label_zh="TinyFish 抓取地址", label_en="TinyFish fetch URL",
       default="https://api.fetch.tinyfish.ai", provider="tinyfish", capabilities=("web_fetch",)),
    _f(key="TINYFISH_TIMEOUT_SECONDS", section="providers", tier="advanced", kind="float",
       help_zh="等待此服务单次响应的最长秒数；超时会返回错误或按当前策略兜底，通常保留默认值。",
       help_en="Maximum seconds to wait for one response from this service. A timeout returns an error or uses the configured fallback; normally leave the default.",
       label_zh="TinyFish 超时（秒）", label_en="TinyFish timeout (seconds)",
       default="150", provider="tinyfish", capabilities=("web_search", "web_fetch")),

    # ---- providers: Yuanbao Search (Tencent Cloud wsa) --------------------
    _f(key="YUANBAO_SECRET_ID", section="providers", tier="enhancement", kind="secret",
       label_zh="元宝搜索 SecretId", label_en="Yuanbao Search SecretId",
       help_zh="腾讯云 API 密钥的 SecretId，要和下面的 SecretKey 一起填。账号需开通元宝搜索；测试会发起一次真实搜索，计入调用额度。",
       help_en="The SecretId of a Tencent Cloud API key, filled in together with the SecretKey below. The account needs Yuanbao Search enabled. Testing runs one real search, which counts against the quota.",
       provider="yuanbao", capabilities=("web_search",),
       key_url="https://console.cloud.tencent.com/cam/capi", docs_url="https://cloud.tencent.com/document/product/1806"),
    _f(key="YUANBAO_SECRET_KEY", section="providers", tier="enhancement", kind="secret",
       label_zh="元宝搜索 SecretKey", label_en="Yuanbao Search SecretKey",
       help_zh="与上面的 SecretId 配对的 SecretKey。",
       help_en="The SecretKey paired with the SecretId above.",
       provider="yuanbao", capabilities=("web_search",), key_url="https://console.cloud.tencent.com/cam/capi"),
    _f(key="YUANBAO_API_URL", section="providers", tier="advanced", kind="url",
       help_zh="元宝搜索接口地址，请求按其中的域名签名；通常无需修改。",
       help_en="Yuanbao Search API URL; requests are signed for its host. Usually unchanged.",
       label_zh="元宝搜索地址", label_en="Yuanbao Search URL",
       default="https://wsa.tencentcloudapi.com", provider="yuanbao", capabilities=("web_search",)),
    _f(key="YUANBAO_TIMEOUT_SECONDS", section="providers", tier="advanced", kind="float",
       help_zh="等待此服务单次响应的最长秒数；超时会返回错误或按当前策略兜底，通常保留默认值。",
       help_en="Maximum seconds to wait for one response from this service. A timeout returns an error or uses the configured fallback; normally leave the default.",
       label_zh="元宝搜索超时（秒）", label_en="Yuanbao Search timeout (seconds)",
       default="30", provider="yuanbao", capabilities=("web_search",)),

    # ---- providers: DeepSeek ----------------------------------------------
    _f(key="DEEPSEEK_API_KEY", section="providers", tier="enhancement", kind="secret",
       label_zh="DeepSeek API Key", label_en="DeepSeek API key",
       help_zh="与 DeepSeek 模型 API 共用 Key，一个 Key 支持网页搜索和抓取；按成功请求次数计费。测试会各发起一次真实请求。",
       help_en="The same key as the DeepSeek model API; one key enables web search and page fetching. Billed per successful request. Testing makes one real request for each capability.",
       provider="deepseek", capabilities=("web_search", "web_fetch"),
       key_url="https://platform.deepseek.com/api_keys", docs_url="https://api-docs.deepseek.com/guides/search"),
    _f(key="DEEPSEEK_API_URL", section="providers", tier="advanced", kind="url",
       help_zh="DeepSeek API 基础地址，程序会自动拼接 /v1/tools/search 和 /v1/tools/fetch；使用官方服务时保留默认值。",
       help_en="DeepSeek API base URL. /v1/tools/search and /v1/tools/fetch are appended automatically; keep the default for the official service.",
       label_zh="DeepSeek 地址", label_en="DeepSeek API URL",
       default="https://api.deepseek.com", provider="deepseek", capabilities=("web_search", "web_fetch")),
    _f(key="DEEPSEEK_TIMEOUT_SECONDS", section="providers", tier="advanced", kind="float",
       help_zh="等待此服务单次响应的最长秒数；超时会返回错误或按当前策略兜底，通常保留默认值。",
       help_en="Maximum seconds to wait for one response from this service. A timeout returns an error or uses the configured fallback; normally leave the default.",
       label_zh="DeepSeek 超时（秒）", label_en="DeepSeek timeout (seconds)",
       default="60", provider="deepseek", capabilities=("web_search", "web_fetch")),

    # ---- providers: SpecStream (experimental) ----------------------------
    _f(key="SPECSTREAM_API_KEY", section="providers", tier="enhancement", kind="secret",
       label_zh="SpecStream API Key", label_en="SpecStream API key",
       help_zh="一个 Key 支持网页搜索和网页正文提取，实验性。测试会各发起一次真实请求。",
       help_en="One key enables web search and page extraction. Experimental. Testing makes one real request for each capability.",
       provider="specstream", capabilities=("web_search", "web_fetch"),
       key_url="https://specstream.ai", docs_url="https://specstream.ai/docs"),
    _f(key="SPECSTREAM_SEARCH_API_URL", section="providers", tier="advanced", kind="url",
       help_zh="SpecStream 搜索接口地址，使用官方服务时保留默认值。",
       help_en="SpecStream search endpoint URL. Keep the default for the official service.",
       label_zh="SpecStream 搜索地址", label_en="SpecStream search API URL",
       default="https://api.specstream.ai/v1/web-search",
       provider="specstream", capabilities=("web_search",)),
    _f(key="SPECSTREAM_FETCH_API_URL", section="providers", tier="advanced", kind="url",
       help_zh="SpecStream 网页提取接口地址，使用官方服务时保留默认值。",
       help_en="SpecStream extract endpoint URL. Keep the default for the official service.",
       label_zh="SpecStream 提取地址", label_en="SpecStream fetch API URL",
       default="https://api.specstream.ai/v1/extract",
       provider="specstream", capabilities=("web_fetch",)),
    _f(key="SPECSTREAM_TIMEOUT_SECONDS", section="providers", tier="advanced", kind="float",
       help_zh="等待此服务单次响应的最长秒数；超时会返回错误或按当前策略兜底，通常保留默认值。",
       help_en="Maximum seconds to wait for one response from this service. A timeout returns an error or uses the configured fallback; normally leave the default.",
       label_zh="SpecStream 超时（秒）", label_en="SpecStream timeout (seconds)",
       default="30", provider="specstream", capabilities=("web_search", "web_fetch")),

    # ---- providers: SearchApi (experimental) -----------------------------
    _f(key="SEARCHAPI_API_KEY", section="providers", tier="enhancement", kind="secret",
       label_zh="SearchApi API Key", label_en="SearchApi API key",
       help_zh="用于网页搜索（Google 自然结果），实验性。测试会发起一次真实搜索。",
       help_en="Enables web search (Google organic results). Experimental. Testing makes one real search.",
       provider="searchapi", capabilities=("web_search",),
       key_url="https://www.searchapi.io", docs_url="https://www.searchapi.io/docs/google"),
    _f(key="SEARCHAPI_API_URL", section="providers", tier="advanced", kind="url",
       help_zh="SearchApi 搜索接口地址，使用官方服务时保留默认值。",
       help_en="SearchApi search endpoint URL. Keep the default for the official service.",
       label_zh="SearchApi 地址", label_en="SearchApi API URL",
       default="https://www.searchapi.io/api/v1/search",
       provider="searchapi", capabilities=("web_search",)),
    _f(key="SEARCHAPI_TIMEOUT_SECONDS", section="providers", tier="advanced", kind="float",
       help_zh="等待此服务单次响应的最长秒数；超时会返回错误或按当前策略兜底，通常保留默认值。",
       help_en="Maximum seconds to wait for one response from this service. A timeout returns an error or uses the configured fallback; normally leave the default.",
       label_zh="SearchApi 超时（秒）", label_en="SearchApi timeout (seconds)",
       default="30", provider="searchapi", capabilities=("web_search",)),
    _f(key="SEARCHAPI_RESOLVE_LINKS", section="providers", tier="advanced", kind="bool",
       label_zh="还原跳转链接", label_en="Resolve redirect links",
       help_zh="Google 会把部分结果链接给成 google.com/goto 跳转。开启时再调用 Google Resolve 接口换成原网页地址，单次搜索最多多花一个超时时长（不超过 60 秒）；没换成的保留跳转链接。关闭则直接返回跳转链接。",
       help_en="Google serves some result links as google.com/goto redirects. On, extra Google Resolve calls swap them for the publisher URLs, adding up to one timeout (at most 60 seconds) to a search; links that do not resolve keep the redirect. Off, the redirects are returned as they are.",
       default="true", provider="searchapi", capabilities=("web_search",)),

    # ---- providers: AnySearch ---------------------------------------------
    _f(key="ANYSEARCH_API_KEY", section="providers", tier="enhancement", kind="secret",
       label_zh="AnySearch API Key", label_en="AnySearch API key",
       help_zh="垂直领域搜索，实验性。", help_en="Vertical-domain search. Experimental.",
       provider="anysearch", capabilities=("vertical_search",),
       key_url="https://www.anysearch.com/console/api-keys",
       docs_url="https://www.anysearch.com/docs"),
    _f(key="ANYSEARCH_API_URL", section="providers", tier="advanced", kind="url",
       help_zh="AnySearch 的完整 MCP 接口地址，包含 /mcp；不是官网首页。",
       help_en="Full AnySearch MCP endpoint including /mcp, not the website home page.",
       label_zh="AnySearch 地址", label_en="AnySearch MCP API URL",
       default="https://api.anysearch.com/mcp", provider="anysearch", capabilities=("vertical_search",)),
    _f(key="ANYSEARCH_TIMEOUT_SECONDS", section="providers", tier="advanced", kind="float",
       help_zh="等待此服务单次响应的最长秒数；超时会返回错误或按当前策略兜底，通常保留默认值。",
       help_en="Maximum seconds to wait for one response from this service. A timeout returns an error or uses the configured fallback; normally leave the default.",
       label_zh="AnySearch 超时（秒）", label_en="AnySearch timeout (seconds)", default="30",
       provider="anysearch", capabilities=("vertical_search",)),

    # ---- providers: Sciverse ----------------------------------------------
    _f(key="SCIVERSE_API_TOKEN", section="providers", tier="enhancement", kind="secret",
       label_zh="Sciverse API Token", label_en="Sciverse API token",
       help_zh="学术论文检索，实验性，只在明确指定时才会被用到。",
       help_en="Academic paper search. Experimental, and only used when asked for explicitly.",
       provider="sciverse", capabilities=("vertical_search",),
       docs_url="https://github.com/opendatalab/Sciverse-Agent-Tools"),
    _f(key="SCIVERSE_API_URL", section="providers", tier="advanced", kind="url",
       help_zh="Sciverse 论文检索服务地址；使用官方服务时保留默认值。",
       help_en="Sciverse paper-search service URL. Keep the default for the official service.",
       label_zh="Sciverse 地址", label_en="Sciverse API URL", default="https://api.sciverse.space",
       provider="sciverse", capabilities=("vertical_search",)),
    _f(key="SCIVERSE_TIMEOUT_SECONDS", section="providers", tier="advanced", kind="float",
       help_zh="等待此服务单次响应的最长秒数；超时会返回错误或按当前策略兜底，通常保留默认值。",
       help_en="Maximum seconds to wait for one response from this service. A timeout returns an error or uses the configured fallback; normally leave the default.",
       label_zh="Sciverse 超时（秒）", label_en="Sciverse timeout (seconds)", default="30",
       provider="sciverse", capabilities=("vertical_search",)),

    # ---- routing -----------------------------------------------------------
    _f(key="SMART_SEARCH_INTENT_ROUTER", section="routing", tier="essential", kind="enum",
       label_zh="路由模式", label_en="Intent router mode",
       help_zh="Jev 优先自动选路；本地模式不调用路由模型。普通搜索始终为单轮。",
       help_en="Jev selects a channel when available; local mode calls no router model. Ordinary search always uses one round.",
       default=Config._DEFAULT_INTENT_ROUTER_MODE,
       choices=("jev", "local")),
    _f(key="TYPESAFE_API_KEY", section="routing", tier="essential", kind="secret",
       label_zh="JEV / TypeSafe API Key", label_en="JEV / TypeSafe API key",
       help_zh="可选。默认使用 Jev 选路；留空会在本地选择已配置的检索渠道。",
       help_en="Optional. The default uses Jev; without a key it selects a configured retrieval channel locally.",
       docs_url="https://docs.typesafe.ai/api"),
    _f(key="TYPESAFE_API_URL", section="routing", tier="advanced", kind="url",
       help_zh="仅 JEV 模式使用的 TypeSafe 基础地址；默认 https://api.typesafe.ai/v1，程序会补上 /systemone。提供 /v1/systemone 的中转站也可以填这里。不是搜索服务商地址。",
       help_en="TypeSafe base URL for JEV mode only. Defaults to https://api.typesafe.ai/v1; /systemone is added automatically. A relay that serves /v1/systemone also works. This is not a search-provider URL.",
       label_zh="TypeSafe 地址", label_en="TypeSafe API URL", default=JEV_DEFAULTS["TYPESAFE_API_URL"]),
    _f(key="TYPESAFE_MODEL", section="routing", tier="advanced", kind="text",
       help_zh="TypeSafe 用来判断渠道和证据的模型标识；与主搜索模型无关，通常保留默认值。",
       help_en="TypeSafe model identifier for judging channels and evidence, separate from the main search model. Usually leave the default.",
       label_zh="JEV 模型", label_en="JEV model", default=JEV_DEFAULTS["TYPESAFE_MODEL"]),
    _f(key="SMART_SEARCH_JEV_TIMEOUT_SECONDS", section="routing", tier="advanced", kind="float",
       help_zh="等待此服务单次响应的最长秒数；超时会返回错误或按当前策略兜底，通常保留默认值。",
       help_en="Maximum seconds to wait for one response from this service. A timeout returns an error or uses the configured fallback; normally leave the default.",
       label_zh="JEV 单次判断超时（秒）", label_en="JEV judgment timeout (seconds)", default=JEV_DEFAULTS["SMART_SEARCH_JEV_TIMEOUT_SECONDS"]),
    _f(key="SMART_SEARCH_JEV_MAX_ROUNDS", section="routing", tier="advanced", kind="int",
       help_zh="仅影响深入搜索。证据足够会提前停止；普通搜索不使用此设置。",
       help_en="Research only. Stops early when sufficient; ordinary search ignores this setting.",
       label_zh="深入搜索最多轮数", label_en="Research maximum rounds", default=JEV_DEFAULTS["SMART_SEARCH_JEV_MAX_ROUNDS"]),
    _f(key="SMART_SEARCH_JEV_MAX_CHANNELS", section="routing", tier="advanced", kind="int",
       help_zh="仅影响深入搜索，每轮并发渠道的上限；普通搜索只选择一个渠道。",
       help_en="Research only: maximum concurrent channels per round. Ordinary search selects one.",
       label_zh="深入搜索每轮渠道数", label_en="Research channels per round", default=JEV_DEFAULTS["SMART_SEARCH_JEV_MAX_CHANNELS"]),
    _f(key="SMART_SEARCH_JEV_RESULTS_PER_CHANNEL", section="routing", tier="advanced", kind="int",
       help_zh="每个检索渠道请求的结果条数；通常保留默认值。",
       help_en="Requested results per retrieval channel. Usually leave the default.",
       label_zh="JEV 每个渠道结果数", label_en="JEV results per channel", default=JEV_DEFAULTS["SMART_SEARCH_JEV_RESULTS_PER_CHANNEL"]),
    _f(key="SMART_SEARCH_JEV_ROUTE_THRESHOLD", section="routing", tier="advanced", kind="float",
       help_zh="0 到 1。渠道适用概率达到此值时才选用；调高会减少选中的渠道。",
       help_en="From 0 to 1. A channel must meet this suitability score to be selected; higher values select fewer channels.",
       label_zh="JEV 渠道适用概率阈值", label_en="JEV channel suitability threshold", default=JEV_DEFAULTS["SMART_SEARCH_JEV_ROUTE_THRESHOLD"]),
    _f(key="SMART_SEARCH_JEV_SUFFICIENCY_THRESHOLD", section="routing", tier="advanced", kind="float",
       help_zh="仅影响深入搜索。0 到 1，证据充分概率达到此值时停止；不代表事实必然正确。",
       help_en="Research only. A 0–1 stopping threshold, not a guarantee of factual correctness.",
       label_zh="深入搜索证据充分阈值", label_en="Research sufficiency threshold", default=JEV_DEFAULTS["SMART_SEARCH_JEV_SUFFICIENCY_THRESHOLD"]),
    _f(key="SMART_SEARCH_JEV_FILTER_RESULTS", section="routing", tier="advanced", kind="bool",
       label_zh="深入搜索过滤无关证据", label_en="Filter research evidence", default=JEV_DEFAULTS["SMART_SEARCH_JEV_FILTER_RESULTS"],
       help_zh="仅影响深入搜索，会增加判断请求；无法保证总费用减少。", help_en="Research only. Adds judgments; overall cost savings are not guaranteed."),
    _f(key="SMART_SEARCH_JEV_FILTER_THRESHOLD", section="routing", tier="advanced", kind="float",
       help_zh="深入搜索开启过滤时生效，范围 0 到 0.49；低于阈值的无关片段才会被过滤。",
       help_en="Research filtering only, from 0 to 0.49. Only low-relevance passages are removed.",
       label_zh="深入搜索过滤阈值", label_en="Research filtering threshold", default=JEV_DEFAULTS["SMART_SEARCH_JEV_FILTER_THRESHOLD"]),
    _f(key="SMART_SEARCH_JEV_SYNTHESIZE", section="routing", tier="advanced", kind="enum",
       label_zh="深入搜索结果汇总", label_en="Research synthesis", default=JEV_DEFAULTS["SMART_SEARCH_JEV_SYNTHESIZE"],
       choices=("false", "auto", "true"), help_zh="仅影响深入搜索：false 返回证据；auto 按需汇总；true 使用独立配置的模型汇总。",
       help_en="Research only: false returns evidence; auto decides; true uses the dedicated model."),
    _f(key="SMART_SEARCH_JEV_SYNTHESIS_API_URL", section="routing", tier="advanced", kind="url",
       label_zh="汇总 API 地址", label_en="Synthesis API URL", placeholder="https://api.example.com/v1",
       help_zh="可选的独立 OpenAI 兼容接口。填写后还需提供 Key 和模型名。",
       help_en="Optional separate OpenAI-compatible endpoint. Also provide its key and model."),
    _f(key="SMART_SEARCH_JEV_SYNTHESIS_API_KEY", section="routing", tier="advanced", kind="secret",
       label_zh="汇总 API Key", label_en="Synthesis API key",
       help_zh="只用于 JEV 最终汇总，不用于检索或 JEV 判断。",
       help_en="Used only for JEV final synthesis, not retrieval or Jev judgments.",
       docs_url="https://platform.openai.com/docs"),
    _f(key="SMART_SEARCH_JEV_SYNTHESIS_MODEL", section="routing", tier="advanced", kind="text",
       label_zh="汇总模型", label_en="Synthesis model",
       help_zh="独立汇总模型名；地址、Key、模型名需要一起填写。",
       help_en="Dedicated synthesis model; URL, key and model must be set together."),
    _f(key="SMART_SEARCH_JEV_SYNTHESIS_API_MODE", section="routing", tier="advanced", kind="enum",
       label_zh="汇总接口模式", label_en="Synthesis API mode", default=JEV_DEFAULTS["SMART_SEARCH_JEV_SYNTHESIS_API_MODE"],
       choices=("chat-completions", "responses"),
       help_zh="选择独立汇总接口的调用模式：chat-completions 或 responses；需与服务商接口一致。",
       help_en="Choose chat-completions or responses for the dedicated synthesis endpoint; it must match the service API."),
    _f(key="SMART_SEARCH_RESEARCH_PREFERRED_PROVIDERS", section="routing", tier="advanced", kind="csv",
       label_zh="优先使用的数据源", label_en="Preferred providers",
       help_zh="逗号分隔的渠道标识。普通和深入搜索均尊重这些偏好及渠道能力。",
       help_en="Comma-separated provider ids, preferred when suitable in both search modes."),
    _f(key="SMART_SEARCH_RESEARCH_DISABLED_PROVIDERS", section="routing", tier="advanced", kind="csv",
       label_zh="禁用的数据源", label_en="Disabled providers",
       help_zh="逗号分隔的渠道标识。普通和深入搜索都不会自动使用这些渠道。",
       help_en="Comma-separated provider ids excluded from automatic routing in both modes."),

    # ---- reliability -------------------------------------------------------
    _f(key="SMART_SEARCH_VALIDATION_LEVEL", section="reliability", tier="advanced", kind="enum",
       label_zh="校验等级", label_en="Validation level",
       help_zh="strict 查得更严也更慢。", help_en="strict checks harder and runs slower.",
       default=Config._DEFAULT_VALIDATION_LEVEL, choices=tuple(sorted(Config._ALLOWED_VALIDATION_LEVELS))),
    _f(key="SMART_SEARCH_FALLBACK_MODE", section="reliability", tier="advanced", kind="enum",
       label_zh="兜底模式", label_en="Fallback mode",
       help_zh="auto 会在一个数据源失败后自动换下一个。",
       help_en="auto moves on to the next provider when one fails.",
       default=Config._DEFAULT_FALLBACK_MODE, choices=tuple(sorted(Config._ALLOWED_FALLBACK_MODES))),
    _f(key="SMART_SEARCH_MINIMUM_PROFILE", section="reliability", tier="advanced", kind="enum",
       label_zh="最低配置检查", label_en="Minimum profile",
       help_zh="standard 要求至少一个已配置并启用的检索渠道；Jev 可选。",
       help_en="standard requires at least one configured and enabled retrieval channel; Jev is optional.",
       default=Config._DEFAULT_MINIMUM_PROFILE, choices=tuple(sorted(Config._ALLOWED_MINIMUM_PROFILES))),
    _f(key="SMART_SEARCH_TIMEOUT_SECONDS", section="reliability", tier="advanced", kind="float",
       label_zh="搜索总预算（秒）", label_en="Search budget (seconds)",
       help_zh="一整条搜索从开始到结束的上限。推理模型慢的时候需要调大。",
       help_en="Ceiling for one whole search. Raise it when a reasoning model is slow.",
       default=Config._DEFAULT_SEARCH_TIMEOUT_SECONDS),
    _f(key="SMART_SEARCH_PROVIDER_COOLDOWN_SECONDS", section="reliability", tier="advanced", kind="float",
       label_zh="失败冷却时长（秒）", label_en="Provider failure cooldown (seconds)",
       help_zh="一个数据源挂了之后多久不再尝试。填 0 关闭冷却。",
       help_en="How long a failing provider is skipped. 0 disables cooldown.",
       default=Config._DEFAULT_PROVIDER_COOLDOWN_SECONDS),
    _f(key="SMART_SEARCH_PROVIDER_FAILURE_THRESHOLD", section="reliability", tier="advanced", kind="int",
       label_zh="冷却触发次数", label_en="Failures before cooldown",
       help_zh="连续失败几次才冷却。鉴权错误第一次就冷却，不看这个值。",
       help_en="Consecutive soft failures before cooldown. Auth errors cool down on the first one regardless.",
       default=Config._DEFAULT_PROVIDER_FAILURE_THRESHOLD),
    _f(key="SMART_SEARCH_RETRY_MAX_ATTEMPTS", section="reliability", tier="advanced", kind="int",
       help_zh="单次请求最多尝试次数，包含首次请求；增大可能延长失败等待时间。",
       help_en="Maximum attempts per request, including the first attempt. Larger values can prolong failures.",
       label_zh="重试次数", label_en="Retry max attempts", default="3"),
    _f(key="SMART_SEARCH_RETRY_MULTIPLIER", section="reliability", tier="advanced", kind="float",
       help_zh="重试等待时间的退避系数；通常保留默认值，避免频繁重试触发限流。",
       help_en="Backoff multiplier for retry delays. Keep the default to avoid retrying too aggressively.",
       label_zh="重试退避倍数", label_en="Retry backoff multiplier", default="1"),
    _f(key="SMART_SEARCH_RETRY_MAX_WAIT", section="reliability", tier="advanced", kind="int",
       help_zh="两次重试之间最长等待秒数，不是整个搜索的总时限。",
       help_en="Maximum delay between retries in seconds, not the total search time limit.",
       label_zh="重试最长等待（秒）", label_en="Retry max wait (seconds)", default="10"),

    # ---- diagnostics -------------------------------------------------------
    _f(key="SMART_SEARCH_LANGUAGE", section="diagnostics", tier="advanced", kind="enum",
       label_zh="CLI 语言", label_en="CLI language", choices=("auto", "zh", "en"), default="auto",
       help_zh="独立 CLI 的语言偏好；App 界面语言在设置中单独选择。",
       help_en="Language for the independent CLI. Choose the App language separately in its settings."),
    _f(key="SMART_SEARCH_DEBUG", section="diagnostics", tier="advanced", kind="bool",
       help_zh="输出更多排错信息；仅排查问题时开启，不会自动验证 API Key。",
       help_en="Enable extra troubleshooting output. Use when diagnosing a problem; this does not validate API keys.",
       label_zh="调试输出", label_en="Debug output", default="false"),
    _f(key="SMART_SEARCH_LOG_LEVEL", section="diagnostics", tier="advanced", kind="text",
       help_zh="日志详细程度：DEBUG、INFO、WARNING、ERROR。默认 INFO 适合日常使用。",
       help_en="Log verbosity: DEBUG, INFO, WARNING or ERROR. INFO is suitable for normal use.",
       label_zh="日志级别", label_en="Log level", default="INFO"),
    _f(key="SMART_SEARCH_LOG_DIR", section="diagnostics", tier="advanced", kind="text",
       help_zh="启用写日志文件时使用的目录；可填绝对路径，相对路径相对于配置文件所在目录。",
       help_en="Directory used when file logging is enabled. Absolute paths are allowed; relative paths use the configuration file directory.",
       placeholder="logs",
       label_zh="日志目录", label_en="Log directory", default="logs"),
    _f(key="SMART_SEARCH_LOG_TO_FILE", section="diagnostics", tier="advanced", kind="bool",
       help_zh="将运行日志写入日志目录；关闭时不写日志文件。",
       help_en="Write runtime logs to the log directory. Disable to avoid writing log files.",
       label_zh="写日志文件", label_en="Log to file", default="false"),
    _f(key="SMART_SEARCH_OUTPUT_CLEANUP", section="diagnostics", tier="advanced", kind="bool",
       help_zh="整理输出文本中的多余标记；不删除配置、日志或结果文件。",
       help_en="Clean unnecessary markers from output text. This does not delete configuration, log or result files.",
       label_zh="清理输出", label_en="Clean up output", default="true"),
    _f(key="SSL_VERIFY", section="diagnostics", tier="advanced", kind="bool",
       label_zh="校验 SSL 证书", label_en="Verify SSL certificates",
       help_zh="关掉只该是临时排查手段。", help_en="Turning this off should only ever be a temporary debugging step.",
       default="true"),
)

def _provider_toggle_fields() -> tuple[ConfigField, ...]:
    existing_keys = {item.key for item in CONFIG_FIELDS}
    toggles = []
    for provider, key in Config.PROVIDER_ENABLED_KEYS.items():
        if key in existing_keys:
            continue
        fields = [item for item in CONFIG_FIELDS if item.provider == provider]
        toggles.append(_f(
            key=key, section=fields[0].section, tier="essential", kind="bool", default="true",
            provider=provider, provider_toggle=True,
            capabilities=tuple(dict.fromkeys(capability for item in fields for capability in item.capabilities)),
            label_zh="启用服务商", label_en="Enable provider",
            help_zh="禁用后保留配置，不再发起请求。保存更改后生效。",
            help_en="Disabling keeps the configuration and stops requests. Takes effect after saving changes.",
        ))
    return tuple(toggles)


CONFIG_FIELDS += _provider_toggle_fields()
FIELDS_BY_KEY: dict[str, ConfigField] = {item.key: item for item in CONFIG_FIELDS}


# Machine-readable status values that reach a user-facing surface. The native
# frontends render whatever the backend hands them, so without a table here the
# UI ends up showing `closed`, `up_to_date` or `provider.test` verbatim in an
# otherwise Chinese window. Frontends look a value up and fall back to printing
# it unchanged, so an unlisted value degrades instead of disappearing.
STATUS_LABELS: dict[str, dict[str, str]] = {
    # provider_health[].state
    "closed": {"zh": "未冷却", "en": "Not cooling down"},
    "cooldown": {"zh": "冷却中", "en": "Cooling down"},
    # test result probe kind
    "main": {"zh": "主搜索探测", "en": "Main-search probe"},
    "live": {"zh": "真实请求", "en": "Live request"},
    "presence": {"zh": "仅检查已填写", "en": "Presence only"},
    "shared": {"zh": "共用凭据", "en": "Shared credential"},
    "none": {"zh": "无探针", "en": "No probe"},
    # connection-test status
    "ok": {"zh": "通过", "en": "Passed"},
    "not_configured": {"zh": "未配置", "en": "Not configured"},
    "configured": {"zh": "已填写，未验证", "en": "Filled in, unverified"},
    "disabled": {"zh": "已停用", "en": "Disabled"},
    "skipped": {"zh": "已跳过", "en": "Skipped"},
    "warning": {"zh": "有警告", "en": "Warning"},
    "timeout": {"zh": "超时", "en": "Timed out"},
    "error": {"zh": "失败", "en": "Failed"},
    "auth_error": {"zh": "鉴权失败", "en": "Auth failed"},
    "config_error": {"zh": "配置有误", "en": "Bad configuration"},
    "rate_limited": {"zh": "被限流", "en": "Rate limited"},
    "network_error": {"zh": "网络错误", "en": "Network error"},
    "parse_error": {"zh": "解析失败", "en": "Parse failed"},
    "quality_error": {"zh": "网页内容不可用", "en": "Unusable page content"},
    "provider_error": {"zh": "服务商报错", "en": "Provider error"},
    "parameter_error": {"zh": "参数有误", "en": "Bad parameter"},
    "runtime_error": {"zh": "运行出错", "en": "Runtime error"},
    "evidence_error": {"zh": "证据缺失", "en": "Evidence missing"},
    # run lifecycle
    "running": {"zh": "进行中", "en": "Running"},
    "cancelling": {"zh": "正在取消", "en": "Cancelling"},
    "cancelled": {"zh": "已取消", "en": "Cancelled"},
    "interrupted": {"zh": "已中断", "en": "Interrupted"},
    "finished": {"zh": "已完成", "en": "Finished"},
    "completed": {"zh": "已完成", "en": "Completed"},
    "failed": {"zh": "失败", "en": "Failed"},
    "stale": {"zh": "记录过期", "en": "Stale"},
    # skill install status
    "up_to_date": {"zh": "已是最新", "en": "Up to date"},
    "missing": {"zh": "未安装", "en": "Not installed"},
    "extra_files": {"zh": "有多余文件", "en": "Extra files present"},
    # config value source
    "environment": {"zh": "环境变量", "en": "Environment variable"},
    "config_file": {"zh": "配置文件", "en": "Config file"},
    "default": {"zh": "默认值", "en": "Default"},
}


def status_label(value: str, lang: str = "zh") -> str:
    """Translate one status value, falling back to the raw value."""
    entry = STATUS_LABELS.get(str(value or "").strip())
    if not entry:
        return str(value or "")
    return entry.get(lang) or entry.get("en") or str(value)


def metadata_payload() -> dict[str, Any]:
    """Serialise sections and fields for the page."""
    return {
        "sections": [
            {
                "id": section.id,
                "order": section.order,
                "label_zh": section.label_zh,
                "label_en": section.label_en,
                "blurb_zh": section.blurb_zh,
                "blurb_en": section.blurb_en,
            }
            for section in sorted(SECTIONS, key=lambda item: item.order)
        ],
        "fields": [
            {
                "key": item.key,
                "section": item.section,
                "tier": item.tier,
                "kind": item.kind,
                "label_zh": item.label_zh,
                "label_en": item.label_en,
                "help_zh": item.help_zh,
                "help_en": item.help_en,
                "default": item.default,
                "choices": list(item.choices),
                "provider": item.provider,
                "capabilities": list(item.capabilities),
                "placeholder": item.placeholder,
                "key_url": item.key_url,
                "docs_url": item.docs_url,
                "provider_toggle": item.provider_toggle,
            }
            for item in CONFIG_FIELDS
        ],
        "status_labels": {key: dict(value) for key, value in STATUS_LABELS.items()},
    }
