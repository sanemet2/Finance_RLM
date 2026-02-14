# Sample: DSPy RLM (Recursive Language Model)
# This is a minimal, readable example you can inspect and tweak.

import dspy


def main() -> None:
    # Configure your primary LM. Adjust provider/model to your environment.
    # Examples (depends on your setup):
    #   lm = dspy.LM(model="openai/gpt-4o-mini")
    #   lm = dspy.LM(model="anthropic/claude-3-5-sonnet")
    #   lm = dspy.LM(model="ollama/llama3.1")
    lm = dspy.LM(model="openai/gpt-4o-mini")
    # Leave rm unset for full-doc mode; set rm only if/when you adopt retrieval (RAG).
    dspy.configure(lm=lm)
    # Example:
    # rm = dspy.Retrieve(k=5)
    # dspy.configure(lm=lm, rm=rm)

    # Optional: use a different (cheaper) model for sub-LLM calls
    # sub_lm = dspy.LM(model="openai/gpt-4o-mini")

    # Build an RLM with a simple signature
    rlm = dspy.RLM(
        "context, query -> answer",
        max_iterations=6,
        max_llm_calls=12,
        verbose=True,
        # sub_lm=sub_lm,
        # tools=[count_words],
    )

    # A long-ish context the RLM will explore using the REPL
    context = """
    In 2024, Team Orion tested a prototype reactor in New Mexico. The public press kit
    listed the test window as June 14–18, and noted that the coolant temperature target
    was 640 K. A later internal memo revised the target to 615 K and moved the final
    test to June 20 due to a sensor delay. The memo also clarified that the prototype
    used a closed-loop helium system.
    """.strip()

    query = "What was the final scheduled test date and the revised coolant target?"

    pred = rlm(context=context, query=query)

    print("Answer:")
    print(pred.answer)

    # The RLM returns a trajectory of REPL steps for inspection/debugging
    # Each entry has: reasoning, code, output
    print("\nTrajectory (first 2 steps):")
    for step in pred.trajectory[:2]:
        print("- reasoning:", step["reasoning"])
        print("  code:", step["code"])
        print("  output:", step["output"])
        print()


# Example custom tool (optional):
# def count_words(text: str) -> int:
#     return len(text.split())


if __name__ == "__main__":
    main()
