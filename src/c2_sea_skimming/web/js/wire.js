// decode binary [length][JSON header][payload]

export function decodeBinaryFrame(buffer) {
    const totalLength = buffer.byteLength;

    if (totalLength < 4) {
        throw new Error("buffer too small to contain 4-byte length prefix");
    }

    const view = new DataView(buffer);
    const n = view.getUint32(0, false);   // false = big-endian

    if (totalLength - 4 < n) {
        throw new Error("header length exceeds buffer");
    }
    const headerBytes = new Uint8Array(buffer, 4, n);
    const headerText = new TextDecoder().decode(headerBytes);
    const header = JSON.parse(headerText);

    const payload = new Uint8Array(buffer, 4 + n);

    return { header, payload };
}