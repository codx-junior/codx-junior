/**
 * Visibility rules of the composer toolbar (`ChatInputToolbar`).
 *
 * They live here, framework free, because they are a contract, not a styling
 * detail, and they can be asserted without mounting a component:
 *
 *   waiting   → the assistant answer is being received. The selectors (project,
 *               model, profiles) MUST stay usable: picking another model only
 *               affects the NEXT message (`Chat.onLLMModelChanged` writes
 *               `chat.llm_model` and saves the chat), so it never has to wait
 *               for the running request. Only the send action is gated, its
 *               button being replaced by the loading dots.
 *   searching → knowledge search in progress: the action area is replaced by
 *               the "Searching..." notice.
 *   readOnly  → the chat cannot be written to: the selectors are hidden.
 */

/**
 * Resolve which parts of the toolbar are visible.
 *
 * @param {{ waiting?: boolean, searching?: boolean, readOnly?: boolean }} [state]
 *   Flags the toolbar receives from its host composer.
 * @return {{ showSelectors: boolean, showActions: boolean, showSendButton: boolean, showLoading: boolean, showSearching: boolean }}
 *   Visibility of every section; `showSendButton` and `showLoading` are
 *   complementary in the action area.
 */
export function composerToolbarLayout({ waiting = false, searching = false, readOnly = false } = {}) {
  return {
    // Never hidden by `waiting`: a busy composer used to replace the whole row
    // (model selector included) with a spinner, so the picker was unreachable
    // until the answer finished.
    showSelectors: !readOnly,
    // The action area keeps its shape; only the knowledge search replaces it.
    showActions: !searching,
    showSearching: searching,
    // The send button is the ONLY action the busy state removes: a second
    // request must not be fired while one is already streaming.
    showSendButton: !waiting,
    showLoading: waiting
  }
}
