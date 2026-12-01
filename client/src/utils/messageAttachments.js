/**
 * Attachments of an ALREADY STORED message.
 *
 * A stored message carries its attachments in two historical shapes: plain
 * objects (what the composer sends) and JSON strings (older records). The API
 * model is `List[ChatAttachment]`, so a JSON string in the payload makes
 * pydantic reject the WHOLE message update: the edit is lost and the picture
 * comes back as the original on the next reload.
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
 * The list returned is normalised (JSON strings parsed), which is what the API
 * field `List[ChatAttachment]` accepts.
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

/**
 * One entry of `message.images` as an object.
 *
 * The API stores the list as serialized `{"src", "alt"}` strings, but older
 * records and the composer carry plain objects (and a bare data URL is a `src`
 * on its own). Parsing every entry keeps one shape for reads and writes.
 *
 * @param {object|string} image Stored image entry.
 * @return {{src: string, alt: string}|null} `null` when there is no picture.
 */
export function imageToJSON(image) {
  if (!image) return null
  if (typeof image === 'string') {
    try {
      const parsed = JSON.parse(image)
      return typeof parsed === 'string' ? { src: parsed, alt: '' } : parsed
    } catch {
      // A bare data URL / path, not JSON.
      return { src: image, alt: '' }
    }
  }
  return image
}

/**
 * The whole `message.images` list in the shape the API accepts (`List[str]`).
 *
 * @param {Array} images Stored images of a message.
 * @return {Array<string>} Serialized `{"src", "alt"}` entries.
 */
export function imagesPayload(images) {
  return (images || [])
    .map(imageToJSON)
    .filter(image => image?.src)
    .map(image => JSON.stringify({ src: image.src, alt: image.alt || '' }))
}

/**
 * The field/value pair that persists ONE picture edited in the image editor.
 *
 * This is the single decision of "where does the edited picture go" — the
 * `attachments` array for an uploaded/pasted picture, `images` for a message
 * picture — shared by the store action that writes it. Returning `null` (an
 * index that no longer exists, an empty payload) means there is nothing to
 * save, so the caller must not send a write at all.
 *
 * @param {object} params
 * @param {object} params.message Message whose picture was edited.
 * @param {string} params.kind `attachments` or `images`.
 * @param {number} params.index Position of the picture inside that list.
 * @param {object|string} params.attachment Edited bytes (or serialized entry).
 * @return {{field: string, value: Array}|null} Payload for the message update.
 */
export function editedMediaUpdate({ message, kind, index, attachment }) {
  if (!message || !Number.isInteger(index) || index < 0) return null

  if (kind === 'images') {
    const stored = message.images || []
    if (index >= stored.length) return null
    const edited = imageToJSON(attachment)
    if (!edited?.src) return null
    const value = imagesPayload(stored)
    value.splice(index, 1, JSON.stringify({ src: edited.src, alt: edited.alt || '' }))
    return { field: 'images', value }
  }

  const stored = message.attachments || []
  if (!stored.length || index >= stored.length) return null
  if (!attachmentToJSON(attachment)) return null
  return {
    field: 'attachments',
    value: replaceMessageAttachment(stored, index, attachment)
  }
}
