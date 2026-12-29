import streamlit as st

from vyapariq import advisor, state, ui

RULES, CLAUDE = "rules", "claude"
MARK = {RULES: (":material/rule:", "Rule-based answer"), CLAUDE: (":material/auto_awesome:", "AI answer from Claude")}
ui.page("Business advisor", "Ask about your profit, stock, customers or local market. Answers use only the figures calculated in this app.")
facts = state.all_facts()
key = st.session_state.get("api_key") or advisor.env_key()
a, b = st.columns([3, 1], vertical_alignment="center")
with a:
    if key:
        st.badge("AI mode: Claude API", icon=":material/auto_awesome:", color="violet")
        st.caption("Questions go to Claude, with a summary of your figures. If Claude can't answer, the built-in rules do, and the answer says so.")
    else:
        st.badge("Rule-based mode: no AI in use", icon=":material/rule:", color="gray")
        st.caption("Fixed rules pick the matching figures and write the answer on this computer. Add an API key for AI answers.")
with b.popover("AI settings", width="stretch"):
    st.text_input("Anthropic API key", type="password", key="api_key_input", help="Kept for this session only. Or set ANTHROPIC_API_KEY in a .env file.")
    if st.button("Use this key") and st.session_state["api_key_input"].strip():
        st.session_state["api_key"] = st.session_state["api_key_input"].strip()
        st.rerun()

chat = st.session_state.setdefault("chat", [])
asked = None
if not chat:
    st.subheader("Recommended actions")
    st.caption("Rule-based, from your own figures. No AI is involved in this list.")
    ui.action_cards(facts["recommended_actions"])
    st.subheader("Try asking")
    cols = st.columns(2)
    for i, q in enumerate(advisor.SUGGESTED):
        if cols[i % 2].button(q, key=f"s{i}", width="stretch"):
            asked = q
for m in chat:
    if m["role"] == "user":
        with st.chat_message("user"):
            st.markdown(m["content"].replace("$", "\\$"))
        continue
    icon, label = MARK[m["kind"]]
    with st.chat_message("assistant", avatar=icon):
        st.badge(label, icon=icon, color="violet" if m["kind"] == CLAUDE else "gray")
        st.markdown(m["content"].replace("$", "\\$"))
        if m["note"]:
            st.caption(m["note"])
asked = st.chat_input("Ask about your business") or asked
if asked:
    history = [{"role": m["role"], "content": m["content"]} for m in chat]
    chat.append({"role": "user", "content": asked})
    kind, note, answer = RULES, "", None
    with st.spinner("Asking Claude…" if key else "Checking your figures…"):
        if key:
            try:
                answer, model = advisor.ask_claude(asked, facts, history, key)
                kind, note = CLAUDE, f"Written by {model}."
                if odd := advisor.unmatched_figures(answer, facts):
                    note += f" These figures aren't in the app's data; Claude may have calculated them, so check before using: {', '.join(odd)}."
            except advisor.AdvisorError as e:
                note = f"Claude was not used. {e}"
        if answer is None:
            answer = advisor.ask_rules(asked, facts)
    chat.append({"role": "assistant", "content": answer, "kind": kind, "note": note})
    st.rerun()
if chat:
    if st.button("Start again"):
        st.session_state["chat"] = []
        st.rerun()
with st.expander("The figures behind these answers"):
    st.json(facts, expanded=1)
