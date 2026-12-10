export class ViewerState {
    constructor() {
        this.sources = {};   // source_id -> { latestFrame, latestDetections, latestStatus }
    }

    // get-or-create a source's state bucket
    getSource(sourceId) {
        if (!this.sources[sourceId]) {
            this.sources[sourceId] = {
                latestFrame: null,
                latestDetections: null,
                latestStatus: null,
                lastSeen: performance.now(),   // when it last spoke (ms)
            };
        }
        return this.sources[sourceId];
    }

    // get-or-create a source's bucket and note that it just spoke
    touch(sourceId) {
        const src = this.getSource(sourceId);
        src.lastSeen = performance.now();
        return src;
    }

    // update methods, called by the event handlers
    updateFrame(sourceId, header, payload) {
        const src = this.touch(sourceId);
        src.latestFrame = { header, payload };
    }

    updateDetections(sourceId, msg) {
        const src = this.touch(sourceId);
        src.latestDetections = msg;
    }

    updateStatus(sourceId, msg) {
        const src = this.touch(sourceId);
        src.latestStatus = msg;
    }
}