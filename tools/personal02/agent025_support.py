"""Experimental adapters over canonical Agent and SQLite; frozen core stays unchanged."""
from xblago.agents.personal_assistant import PersonalAssistantAgent as BaseAgent, _safe_history_text
from xblago.core.conversation import model_history, understand
from xblago.core.llm import ChatContext, LlmProviderError
from xblago.core.messages import ConversationTurn
import secrets

class PersonalAssistantAgent(BaseAgent):
    def respond_ephemeral(self, text: str, *, memory: dict | None = None,
                          history: tuple[ConversationTurn, ...] = (),
                          purpose: str = "conversation", context_version: str | None = None) -> str:
        """Generate without memory extraction, mutations or history recorders.

        The caller owns consent, use-scoped context, provenance validation and
        G09 checks before delivery. This method confers no storage authority.
        Provider failures propagate so they cannot be mistaken for a saved fact.
        """
        safe = _safe_history_text(text)
        history = model_history(history)
        context = ChatContext(agent_profile=self.profile, user_text=safe,
                              memory={} if memory is None else memory, history=history,
                              conversation=understand(safe, history), purpose=purpose,
                              context_version=context_version)
        result = self.chat_provider.generate(context)
        if not isinstance(result, str) or not result.strip() or len(result) > 32000:
            raise LlmProviderError("Invalid ephemeral assistant response")
        return result


def upsert_with_source(store,uid,key,value,category,source,status,confidence):
    """Version use/provenance on the same canonical row family, atomically.

    Delegate value changes to the existing writer. Only equal-value/source-only
    changes need an explicit successor; no table, migration or alternate store.
    """
    import json
    from datetime import datetime,timezone
    with store._locked_transaction() as db:
        row=db.execute("SELECT * FROM semantic_memory WHERE blago_user_id=? AND memory_key=? AND status IN ('confirmed','candidate') ORDER BY updated_at DESC,id DESC LIMIT 1",(uid,key)).fetchone()
        encoded=json.dumps(value,ensure_ascii=False)
        if row and row['value_json']==encoded and row['status']==status:
            if row['source']==source and row['category']==category and row['confidence']==confidence:
                return store.upsert_semantic_memory(uid,key,value,category,source,status,confidence)
            # Canonical validation still runs before writing a source successor.
            from xblago.core.storage import _validate_semantic_input
            _validate_semantic_input(key,value,category,status,confidence)
            now=datetime.now(timezone.utc).isoformat();new_id=secrets.token_hex(16)
            db.execute("UPDATE semantic_memory SET status='superseded',updated_at=? WHERE id=?",(now,row['id']))
            db.execute("INSERT INTO semantic_memory(id,blago_user_id,memory_key,value_json,category,source,status,confidence,created_at,updated_at,supersedes_id) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(new_id,uid,key,encoded,category,source,status,confidence,now,now,row['id']))
            return next(x for x in store.all_semantic_memory(uid,include_inactive=True) if x.record_id==new_id)
        return store.upsert_semantic_memory(uid,key,value,category,source,status,confidence)
