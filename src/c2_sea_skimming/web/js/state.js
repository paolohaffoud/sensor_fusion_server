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
            };
        }
        return this.sources[sourceId];
    }

    // update methods, called by the event handlers
    updateFrame(sourceId, header, payload) {
        const src = this.getSource(sourceId);
        src.latestFrame = { header, payload };
    }

    updateDetections(sourceId, msg) {
        const src = this.getSource(sourceId);
        src.latestDetections = { msg };
    }

    updateStatus(sourceId, msg) {
        const src = this.getSource(sourceId);
        src.latestStatus = { msg };
    }
}