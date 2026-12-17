import { decodeBinaryFrame } from "./wire.js";

export class Connection {
    constructor(url) {
        this.url = url;
        this.listeners = {};   // eventType -> array of callback functions
        this.ws = null;
    }

    // register a callback for an event type
    on(eventType, callback) {
        if (!this.listeners[eventType]) {
            this.listeners[eventType] = [];
        }
        this.listeners[eventType].push(callback);
    }

    // fire all callbacks registered for an event type
    emit(eventType, data) {
        const callbacks = this.listeners[eventType] || [];
        for (const cb of callbacks) {
            cb(data);
        }
    }

    // open the socket and wire up handlers
    connect() {
        this.ws = new WebSocket(this.url);
        this.ws.binaryType = "arraybuffer";

        this.ws.onopen = () => {
            console.log("connection: open");
        };

        this.ws.onmessage = (event) => {
            this.handleMessage(event.data);
        };

        this.ws.onclose = () => {
            console.log("connection: closed");
        };

        this.ws.onerror = (err) => {
            console.error("connection: error", err);
        };
    }

    // decode a raw message and emit the right event
    handleMessage(data) {
        if (data instanceof ArrayBuffer) {
            // binary: frame or alert
            const { header, payload } = decodeBinaryFrame(data);
            const mtype = header.type;
            if (mtype === "frame") {
                this.emit("frame", { header, payload });
            } else if (mtype === "alert") {
                this.emit("alert", { header, payload });
            } else {
                console.warn("connection: unknown binary type", mtype);
            }
        } else {
            // text: detection, radar_plots, status, or the server's last_seen and sensor_poses
            const msg = JSON.parse(data);
            const mtype = msg.type;
            if (mtype === "detection") {
                this.emit("detection", msg);
            } else if (mtype === "radar_plots") {
                this.emit("radar_plots", msg);   // nothing draws these yet
            } else if (mtype === "status") {
                this.emit("status", msg);
            } else if (mtype === "last_seen") {
                this.emit("last_seen", msg);
            } else if (mtype === "sensor_poses") {
                this.emit("sensor_poses", msg);   // nothing shows these yet
            } else {
                console.warn("connection: unknown text type", mtype);
            }
        }
    }
}