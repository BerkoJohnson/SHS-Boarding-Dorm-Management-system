/**
 * Mobile-First Cross-Browser Camera QR Code Scanner for Gate Security
 * Eden Senior High School Boarding Management System
 * Uses Html5Qrcode for universal iOS Safari, Android Chrome, and Desktop support
 */

function playScanBeep() {
    try {
        const AudioContext = window.AudioContext || window.webkitAudioContext;
        if (!AudioContext) return;
        const ctx = new AudioContext();
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.setValueAtTime(880, ctx.currentTime); // 880 Hz (A5 beep)
        gain.gain.setValueAtTime(0.15, ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.12);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start();
        osc.stop(ctx.currentTime + 0.12);
    } catch (e) {
        // Audio context may be restricted before user interaction
    }
}

function triggerHaptic() {
    if (navigator.vibrate) {
        try {
            navigator.vibrate([80]);
        } catch (e) {}
    }
}

document.addEventListener("alpine:init", () => {
    Alpine.data("gateTerminalScanner", () => ({
        cameraOpen: false,
        scanStatus: "",
        cameraStatusLabel: "",
        cameraSupported: Boolean(
            window.isSecureContext &&
            navigator.mediaDevices &&
            navigator.mediaDevices.getUserMedia
        ),
        html5QrCode: null,
        isScanning: false,

        async init() {
            this.cameraStatusLabel = !window.isSecureContext
                ? "Camera requires HTTPS or localhost"
                : this.cameraSupported
                  ? "Camera supported; permission may be needed"
                  : "Camera API unavailable";
        },

        async toggleCamera() {
            if (this.cameraOpen) {
                await this.stopCamera();
            } else {
                await this.startCamera();
            }
        },

        async startCamera() {
            if (typeof Html5Qrcode === "undefined") {
                this.scanStatus = "Scanner engine loading... please refresh.";
                this.cameraOpen = true;
                return;
            }

            if (!window.isSecureContext) {
                this.cameraOpen = true;
                this.scanStatus = "Camera access requires HTTPS or localhost in modern mobile browsers.";
                return;
            }
            if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
                this.cameraOpen = true;
                this.scanStatus = "Camera scanning is not supported by this browser.";
                return;
            }

            this.cameraOpen = true;
            this.scanStatus = "Starting camera...";

            // Wait for DOM element #gate-qr-reader to be unhidden by Alpine
            await this.$nextTick();

            try {
                if (!this.html5QrCode) {
                    this.html5QrCode = new Html5Qrcode("gate-qr-reader");
                }

                const config = {
                    fps: 10,
                    qrbox: { width: 220, height: 220 },
                    aspectRatio: 1.0,
                };

                await this.html5QrCode.start(
                    { facingMode: "environment" },
                    config,
                    (decodedText, decodedResult) => {
                        this.onCodeScanned(decodedText);
                    },
                    (errorMessage) => {
                        // Per-frame parse failure is expected while no QR is in view
                    }
                );

                this.isScanning = true;
                this.scanStatus = "Align student pass QR within frame";
            } catch (err) {
                console.error("Camera start error:", err);
                const msg = err && err.name === "NotAllowedError" 
                    ? "Camera permission was denied. Please allow camera access in browser settings."
                    : "Unable to start camera. Please verify device camera is available.";
                this.scanStatus = msg;
                setTimeout(() => {
                    this.stopCamera();
                }, 3500);
            }
        },

        onCodeScanned(code) {
            if (!code) return;
            playScanBeep();
            triggerHaptic();
            this.scanStatus = "Pass QR recognized!";

            const input = document.getElementById("gate-scan-input");
            if (input) {
                input.value = code.trim();
                // Trigger HTMX search event to fetch pass details
                if (window.htmx) {
                    htmx.trigger(input, "input");
                }
            }

            // Briefly show confirmation and stop camera
            setTimeout(async () => {
                await this.stopCamera();
            }, 350);
        },

        async stopCamera() {
            if (this.html5QrCode && this.isScanning) {
                try {
                    await this.html5QrCode.stop();
                } catch (err) {
                    console.warn("Html5Qrcode stop error:", err);
                }
                try {
                    this.html5QrCode.clear();
                } catch (e) {}
                this.isScanning = false;
            }
            this.cameraOpen = false;
            this.scanStatus = "";
        }
    }));
});
