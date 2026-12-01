/**
 * Attachments of an ALREADY STORED message.
 *
 * A stored message carries its attachments in two historical shapes: plain
 * objects (what the composer sends) and JSON strings (older records, and the
 * shape `ChatEntry.saveEditedAttachment` keeps for them). The API model is
 * `List[ChatAttachment]`, so a JSON string in the payload makes pydantic reject
 * the WHOLE message update: the edit was lost and the picture came back as the
 * original on the next reload.
 *
 * These helpers keep ONE implementation of "take an edited attachment, write it
 * into the list and hand the list to the API".
 */

/**
 * Plain-object form of an attachment, whatever shape it arrives in.
 *
 * @param {object|string|ChatAttachment} attachment Attachment instance, object
 *   or JSON string.
 * @return {object|null} Plain JSON object, or null when unparseable.
 */
export function attachmentToJSON(attachment) {
  if (!attachment) return null
  if (typeof attachment === 'string') {
    try {
      return JSON.parse(attachment)
    } catch {
      return null
    }
  }
  return attachment.toJSON ? attachment.toJSON() : { ...attachment }
}

/**
 * The whole attachment list in the shape the API accepts.
 *
 * Every entry is normalised (JSON strings parsed) and the unparseable ones are
 * dropped: sending them would fail the entire message write.
 *
 * @param {Array} attachments Stored attachments of a message.
 * @return {Array<object>} API payload.
 */
export function attachmentsPayload(attachments) {
  return (attachments || []).map(attachmentToJSON).filter(Boolean)
}

/**
 * Replaces ONE attachment of the list with the edited version.
 *
 * Mirror of `ChatEntry.saveEditedAttachment`: the list is returned normalised,
 * but an edit keeps the serialisation the message already used when the caller
 * asks for it (`keepStrings`), so a legacy record is not silently reshaped by
 * the act of editing one picture.
 *
 * @param {Array} attachments Stored attachments of a message.
 * @param {number} index Index of the edited attachment.
 * @param {object|string|ChatAttachment} attachment Edited attachment.
 * @return {Array} New list, ready to be persisted.
 */
export function replaceMessageAttachment(attachments, index, attachment) {
  const list = attachmentsPayload(attachments)
  const edited = attachmentToJSON(attachment)
  if (!edited || !Number.isInteger(index) || index < 0 || index >= list.length) {
    return list
  }
  list.splice(index, 1, edited)
  return list
}
