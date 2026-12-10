// render.js — LAYER 3: draw current state onto a canvas. Deliberately minimal.

const STALE_S = 3;   // seconds of silence before the NO DATA banner

export class Renderer {
    constructor(canvas, statusEl) {
        this.canvas = canvas;
        this.ctx = canvas.getContext("2d");   // the 2D drawing context
        this.statusEl = statusEl;              // a DOM element for the status line
        this.currentImage = null;              // the latest decoded frame image
    }

    // Convert JPEG payload bytes into an Image and store it. Async: the image
    // loads on its own time, so we draw once it's ready.
    setFrame(payload) {
        // payload is a Uint8Array of JPEG bytes.
        const blob = new Blob([payload], { type: "image/jpeg" });
        const url = URL.createObjectURL(blob);
        const img = new Image();
        img.onload = () => {
            this.currentImage = img;
            URL.revokeObjectURL(url);   // free the temporary URL once loaded
        };
        img.src = url;
    }

    // Draw everything: the frame image, then the boxes, then update status text.
    draw(sourceState) {
        const ctx = this.ctx;
        const { width, height } = this.canvas;

        // clear
        ctx.clearRect(0, 0, width, height);

        // 1. draw the frame image (if we have one), stretched to canvas size
        if (this.currentImage) {
            ctx.drawImage(this.currentImage, 0, 0, width, height);
        }

        // 2. draw detection boxes (if any)
        const det = sourceState.latestDetections;
        if (det && det.detections) {
            this.drawBoxes(det);
        }

        // 3. status line
        const st = sourceState.latestStatus;
        if (st && this.statusEl) {
            this.statusEl.textContent = JSON.stringify(st);
        }

        // 4. warn when the source has gone quiet
        const quiet = (performance.now() - sourceState.lastSeen) / 1000;
        if (quiet > STALE_S) {
            ctx.fillStyle = "rgba(0, 0, 0, 0.6)";
            ctx.fillRect(0, 0, width, height);
            ctx.fillStyle = "orange";
            ctx.font = "24px sans-serif";
            ctx.fillText(`NO DATA — ${Math.round(quiet)} s`, 16, 36);
        }
    }

    // Draw each detection's bbox, scaled from frame coords to canvas coords.
    drawBoxes(det) {
        const ctx = this.ctx;
        const [frameW, frameH] = det.frame_size;      // coordinate space of the boxes
        const scaleX = this.canvas.width / frameW;
        const scaleY = this.canvas.height / frameH;

        ctx.strokeStyle = "lime";
        ctx.lineWidth = 2;
        ctx.font = "14px sans-serif";
        ctx.fillStyle = "lime";

        for (const d of det.detections) {
            const [x, y, w, h] = d.bbox;
            const scaledX = x*scaleX;
            const scaledY = y*scaleY;
            const scaledW = w*scaleX;
            const scaledH = h*scaleY;
            ctx.strokeRect(scaledX, scaledY, scaledW, scaledH)
            ctx.fillText(d.track_id ?? d.id ?? "", scaledX, scaledY - 4);
        }
    }
}