from __future__ import annotations

import logging
import time
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple, Union

import gradio as gr
from langgraph.errors import GraphRecursionError

from src.luojia_micro_vacation.graph.workflow import app as graph_app
from src.luojia_micro_vacation.schemas import TravelPlan


logger = logging.getLogger(__name__)

DEFAULT_RESULT_MARKDOWN = """
## \u7b49\u4f60\u53d1\u51fa\u5468\u672b\u6307\u4ee4

\u5728\u5de6\u4fa7\u8f93\u5165\u4f60\u7684\u9700\u6c42\uff0c\u4f8b\u5982\uff1a

- \u60f3\u5728\u6b66\u5927\u9644\u8fd1\u627e\u4e2a\u5b89\u9759\u5496\u5561\u9986\u770b\u4e66\uff0c\u518d\u53bb\u5403\u6e56\u5317\u83dc
- \u60f3\u5b89\u6392\u4e00\u4e2a\u9002\u5408\u60c5\u4fa3\u6563\u6b65\u548c\u62cd\u7167\u7684\u534a\u65e5\u7ea6\u4f1a
- \u60f3\u4e00\u4e2a\u4eba\u4f4e\u9884\u7b97\u653e\u677e\u4e00\u4e0b\uff0c\u6700\u597d\u6b65\u884c\u53ef\u8fbe
""".strip()

EXAMPLE_QUERIES = [
    ["\u6211\u60f3\u5728\u6b66\u5927\u9644\u8fd1\u627e\u4e2a\u5b89\u9759\u7684\u5496\u5561\u9986\u770b\u4e66\uff0c\u9884\u7b9750\u5185\uff0c\u7136\u540e\u53bb\u5403\u4e2a\u6e56\u5317\u83dc"],
    ["\u5e2e\u6211\u5b89\u6392\u4e00\u4e2a\u9002\u5408\u60c5\u4fa3\u7684\u6b66\u5927\u5468\u8fb9\u534a\u65e5\u7ea6\u4f1a\uff0c\u60f3\u62cd\u7167\uff0c\u4e5f\u60f3\u5403\u70b9\u597d\u5403\u7684"],
    ["\u6211\u4e00\u4e2a\u4eba\u60f3\u5728\u5468\u672b\u4e0b\u5348\u51fa\u53bb\u8d70\u8d70\uff0c\u9884\u7b9780\u4ee5\u5185\uff0c\u6700\u597d\u6b65\u884c\u5c31\u80fd\u5b8c\u6210"],
    ["\u60f3\u548c\u670b\u53cb\u5728\u6b66\u6c49\u5927\u5b66\u9644\u8fd1\u805a\u9910\u518d\u6563\u6b65\uff0c\u522b\u592a\u8d35\uff0c\u6c1b\u56f4\u8f7b\u677e\u4e00\u70b9"],
]

TRANSPORT_LABELS = {
    "walk": "\u6b65\u884c",
    "bike": "\u9a91\u884c",
    "bus": "\u516c\u4ea4",
    "subway": "\u5730\u94c1",
    "taxi": "\u6253\u8f66",
    "mixed": "\u6df7\u5408\u4ea4\u901a",
}


def _coerce_travel_plan(item: Any) -> TravelPlan:
    if isinstance(item, TravelPlan):
        return item
    if isinstance(item, dict):
        return TravelPlan.model_validate(item)
    return TravelPlan.model_validate(item.model_dump())


def format_plan_to_markdown(
    final_plan: Sequence[Union[TravelPlan, Dict[str, Any]]]
) -> str:
    """Render the graph's final structured plan into a readable Markdown timeline."""

    if not final_plan:
        return (
            "## \u6682\u65f6\u8fd8\u6ca1\u89c4\u5212\u6210\u529f\n\n"
            "\u8fd9\u6b21\u6d41\u8f6c\u6ca1\u6709\u4ea7\u51fa\u53ef\u5c55\u793a\u7684\u884c\u7a0b\u3002"
            "\u4f60\u53ef\u4ee5\u518d\u8865\u5145\u4e00\u70b9\u504f\u597d\uff0c\u6bd4\u5982\u9884\u7b97\u3001"
            "\u4eba\u6570\u3001\u51fa\u53d1\u5730\u6216\u60f3\u8981\u7684\u6c1b\u56f4\uff0c"
            "\u6211\u4f1a\u66f4\u5bb9\u6613\u6536\u655b\u5230\u53ef\u6267\u884c\u65b9\u6848\u3002"
        )

    normalized_plan = [_coerce_travel_plan(item) for item in final_plan]
    lines: List[str] = [
        "## \u4f60\u7684\u73de\u73c8\u5fae\u6e38\u65f6\u95f4\u8f74",
        "",
        "\u4ee5\u4e0b\u8def\u7ebf\u7531 Agent \u7ed3\u5408\u9ad8\u5fb7\u5730\u56fe\u5de5\u5177\u5b9e\u65f6\u89c4\u5212\uff0c"
        "\u9002\u5408\u672c\u5730\u9a8c\u8bc1\u4e0e\u8c03\u8bd5\uff1a",
        "",
    ]

    for index, stop in enumerate(normalized_plan, start=1):
        transport_mode = TRANSPORT_LABELS.get(
            getattr(stop.transport_mode, "value", str(stop.transport_mode)),
            str(stop.transport_mode),
        )
        lines.extend(
            [
                f"### {index}. {stop.time} · {stop.place_name}",
                f"- \u4ea4\u901a\u65b9\u5f0f\uff1a{transport_mode}",
                f"- \u6253\u5361\u7406\u7531\uff1a{stop.stay_recommendation}",
                f"- \u4eba\u5747\u9884\u4f30\uff1a{stop.estimated_cost}",
                f"- \u505c\u7559\u5efa\u8bae\uff1a{stop.stay_recommendation}",
                "",
            ]
        )

    lines.extend(
        [
            "---",
            "\u5982\u679c\u4f60\u60f3\u7ee7\u7eed\u8c03\u8bd5\uff0c\u53ef\u4ee5\u76f4\u63a5\u6362\u4e00\u4e2a\u573a\u666f\u63cf\u8ff0\uff0c"
            "\u6216\u8865\u5145\u201c\u9884\u7b97 / \u4eba\u6570 / \u504f\u597d\u6c1b\u56f4 / "
            "\u662f\u5426\u63a5\u53d7\u9a91\u884c\u201d\u7b49\u7ea6\u675f\u3002",
        ]
    )
    return "\n".join(lines)


def _log_state_messages(messages: Iterable[Any]) -> None:
    for index, message in enumerate(messages):
        message_type = getattr(message, "type", message.__class__.__name__)
        logger.info("State message[%s] type=%s", index, message_type)

        tool_calls = getattr(message, "tool_calls", None) or []
        if tool_calls:
            logger.info(
                "State message[%s] requested tools=%s",
                index,
                [
                    {
                        "name": tool_call.get("name"),
                        "args": tool_call.get("args", {}),
                    }
                    for tool_call in tool_calls
                ],
            )


def process_query(
    user_input: str, history: Optional[List[Tuple[str, str]]]
) -> Tuple[str, List[Tuple[str, str]], str]:
    """Invoke the graph with the user's query and return formatted Markdown."""

    history = history or []
    cleaned_input = (user_input or "").strip()
    if not cleaned_input:
        return (
            "## \u8fd8\u5dee\u4e00\u53e5\u9700\u6c42\n\n"
            "\u8bf7\u5148\u8f93\u5165\u4f60\u8fd9\u6b21\u60f3\u5b89\u6392\u7684\u5468\u672b"
            "\u5fae\u5ea6\u5047\u9700\u6c42\uff0c\u6211\u518d\u5f00\u59cb\u89c4\u5212\u3002",
            history,
            "",
        )

    logger.info("Received user query: %s", cleaned_input)
    started_at = time.perf_counter()

    try:
        logger.info(
            "Invoking LangGraph app with standard user message payload and recursion_limit=15."
        )
        result_state = graph_app.invoke(
            {"messages": [("user", cleaned_input)]},
            config={"recursion_limit": 15},
        )
        elapsed = time.perf_counter() - started_at
        logger.info("Graph invocation finished in %.2f seconds.", elapsed)

        messages = result_state.get("messages", [])
        _log_state_messages(messages)

        final_plan = result_state.get("final_plan") or []
        logger.info("Parsed final_plan items=%s", len(final_plan))

        if not final_plan:
            fallback_markdown = (
                "## \u8fd9\u6b21\u8fd8\u6ca1\u751f\u6210\u6700\u7ec8\u884c\u7a0b\n\n"
                "Agent \u5df2\u5b8c\u6210\u4e00\u8f6e\u63a8\u7406\uff0c\u4f46\u8fd8\u6ca1\u6709"
                "\u6210\u529f\u63d0\u4ea4\u7ed3\u6784\u5316\u8def\u7ebf\u3002\u4f60\u53ef\u4ee5"
                "\u628a\u9700\u6c42\u8bf4\u5f97\u518d\u5177\u4f53\u4e00\u70b9\uff0c\u4f8b\u5982"
                "\uff1a\u4eba\u6570\u3001\u9884\u7b97\u3001\u60f3\u5403\u4ec0\u4e48\u3001"
                "\u662f\u5426\u5fc5\u987b\u6b65\u884c\u53ef\u8fbe\u3002"
            )
            updated_history = history + [(cleaned_input, fallback_markdown)]
            return fallback_markdown, updated_history, ""

        rendered_markdown = format_plan_to_markdown(final_plan)
        updated_history = history + [(cleaned_input, rendered_markdown)]
        return rendered_markdown, updated_history, ""
    except GraphRecursionError as exc:
        elapsed = time.perf_counter() - started_at
        logger.exception(
            "Graph recursion limit reached after %.2f seconds: %s", elapsed, exc
        )
        fallback_markdown = (
            "## 这次规划被自动中止了\n\n"
            "Agent 在有限步数内没有收敛出结果，系统已触发熔断保护。"
            "你可以稍微缩短需求，或者明确一点：先找什么、再去哪、预算大概多少。"
        )
        updated_history = history + [(cleaned_input, fallback_markdown)]
        return fallback_markdown, updated_history, ""
    except Exception as exc:
        elapsed = time.perf_counter() - started_at
        logger.exception("Graph invocation failed after %.2f seconds: %s", elapsed, exc)
        fallback_markdown = (
            "## \u89c4\u5212\u8fc7\u7a0b\u4e2d\u51fa\u4e86\u70b9\u5c0f\u95ee\u9898\n\n"
            "\u8fd9\u6b21\u672c\u5730\u8c03\u8bd5\u6ca1\u6709\u987a\u5229\u5b8c\u6210\uff0c"
            "\u4f60\u53ef\u4ee5\u67e5\u770b\u7ec8\u7aef\u65e5\u5fd7\u5b9a\u4f4d\u662f\u54ea\u4e00\u6b65"
            "\u5931\u8d25\u4e86\u3002\u5982\u679c\u4f60\u613f\u610f\uff0c\u4e5f\u53ef\u4ee5\u6362"
            "\u4e00\u4e2a\u66f4\u660e\u786e\u7684\u8f93\u5165\u518d\u8bd5\u4e00\u6b21\u3002"
        )
        updated_history = history + [(cleaned_input, fallback_markdown)]
        return fallback_markdown, updated_history, ""


def _reset_ui() -> Tuple[str, List[Tuple[str, str]], str]:
    return DEFAULT_RESULT_MARKDOWN, [], ""


def create_ui() -> gr.Blocks:
    """Create and return the Gradio Blocks UI for local MVP validation."""

    with gr.Blocks(
        title="\u73de\u73c8\u5fae\u6e38 AI \u89c4\u5212\u5e08 (LangGraph \u8c03\u8bd5\u7248)",
    ) as demo:
        history_state = gr.State([])

        gr.Markdown(
            """
            # \u73de\u73c8\u5fae\u6e38 AI \u89c4\u5212\u5e08 (LangGraph \u8c03\u8bd5\u7248)

            \u7528\u81ea\u7136\u8bed\u8a00\u63cf\u8ff0\u4f60\u7684\u5468\u672b\u5fae\u5ea6\u5047\u9700\u6c42\uff0c
            \u53f3\u4fa7\u4f1a\u5c55\u793a Agent \u57fa\u4e8e LangGraph + \u9ad8\u5fb7\u5de5\u5177
            \u751f\u6210\u7684\u7ed3\u6784\u5316\u8def\u7ebf\u3002
            """
        )

        with gr.Row():
            with gr.Column(scale=4):
                user_input = gr.Textbox(
                    label="\u8f93\u5165\u4f60\u7684\u9700\u6c42",
                    placeholder=(
                        "\u4f8b\u5982\uff1a\u6211\u60f3\u5728\u6b66\u5927\u9644\u8fd1"
                        "\u627e\u4e2a\u5b89\u9759\u7684\u5496\u5561\u9986\u770b\u4e66\uff0c"
                        "\u9884\u7b9750\u5185\uff0c\u7136\u540e\u53bb\u5403\u4e2a\u6e56\u5317\u83dc"
                    ),
                    lines=8,
                )
                with gr.Row():
                    submit_button = gr.Button(
                        "\u5f00\u59cb\u89c4\u5212", variant="primary"
                    )
                    clear_button = gr.Button("\u6e05\u7a7a", variant="secondary")

                gr.Examples(examples=EXAMPLE_QUERIES, inputs=user_input)

            with gr.Column(scale=5):
                output_markdown = gr.Markdown(value=DEFAULT_RESULT_MARKDOWN)

        submit_button.click(
            fn=process_query,
            inputs=[user_input, history_state],
            outputs=[output_markdown, history_state, user_input],
        )
        user_input.submit(
            fn=process_query,
            inputs=[user_input, history_state],
            outputs=[output_markdown, history_state, user_input],
        )
        clear_button.click(
            fn=_reset_ui,
            inputs=[],
            outputs=[output_markdown, history_state, user_input],
        )

    return demo
