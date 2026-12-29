import { type RefCallback, useCallback, useEffect, useEffectEvent, useRef, useState } from "react";

const PREVIEW_EDGES = [720, 1280] as const;
const FRAME_INTERVAL_MS = 100;

// Эффект перезапускается при смене элемента: портал antd монтирует video позже
// первого эффекта и создаёт его заново при переключении между Modal и Drawer
export function useReceiptCamera(
  enabled: boolean,
  onRead: (qrraw: string) => void,
  onError: (message: string) => void,
): RefCallback<HTMLVideoElement> {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const attachmentRef = useRef<symbol | null>(null);
  const [attachment, setAttachment] = useState<symbol | null>(null);
  const attachVideo = useCallback((element: HTMLVideoElement | null) => {
    videoRef.current = element;
    attachmentRef.current = element ? Symbol() : null;
    setAttachment(attachmentRef.current);
  }, []);
  const read = useEffectEvent(onRead);
  const fail = useEffectEvent(onError);

  useEffect(() => {
    const video = videoRef.current;
    if (!enabled || !video || attachment !== attachmentRef.current) return;
    let stopped = false;
    let stream: MediaStream | undefined;
    let frame = 0;

    function stop() {
      stopped = true;
      cancelAnimationFrame(frame);
      stream?.getTracks().forEach((track) => {
        track.removeEventListener("ended", onCameraEnded);
        track.stop();
      });
      stream = undefined;
      if (video) video.srcObject = null;
    }

    function onCameraEnded() {
      stop();
      fail("Доступ к камере прерван. Повторите сканирование.");
    }

    async function start(video: HTMLVideoElement) {
      if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
        fail("Камера недоступна. Откройте приложение по HTTPS в браузере с доступом к камере.");
        return;
      }

      try {
        const { default: decode } = await import("jsqr");
        if (stopped) return;
        const acquired = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: "environment" } },
          audio: false,
        });
        if (stopped) {
          acquired.getTracks().forEach((track) => track.stop());
          return;
        }
        stream = acquired;
        stream.getVideoTracks().forEach((track) => track.addEventListener("ended", onCameraEnded));
        video.srcObject = stream;
        await video.play();
        if (stopped) return;
        const canvas = document.createElement("canvas");
        const context = canvas.getContext("2d", { willReadFrequently: true });
        if (!context) throw new Error();
        let lastFrame = -Infinity;
        let useLargeFrame = false;

        function scan(timestamp: number) {
          if (stopped || !context) return;
          try {
            if (
              timestamp - lastFrame >= FRAME_INTERVAL_MS &&
              video.videoWidth &&
              video.videoHeight
            ) {
              lastFrame = timestamp;
              const edge = useLargeFrame ? PREVIEW_EDGES[1] : PREVIEW_EDGES[0];
              useLargeFrame = !useLargeFrame;
              const scale = Math.min(1, edge / Math.max(video.videoWidth, video.videoHeight));
              const width = Math.max(1, Math.round(video.videoWidth * scale));
              const height = Math.max(1, Math.round(video.videoHeight * scale));
              if (canvas.width !== width) canvas.width = width;
              if (canvas.height !== height) canvas.height = height;
              context.drawImage(video, 0, 0, width, height);
              const pixels = context.getImageData(0, 0, width, height);
              const result = decode(pixels.data, width, height);
              if (result?.data) {
                stop();
                read(result.data);
                return;
              }
            }
            frame = requestAnimationFrame(scan);
          } catch {
            stop();
            fail("Не удалось считать кадр с камеры.");
          }
        }

        frame = requestAnimationFrame(scan);
      } catch (error) {
        if (stopped) return;
        stop();
        fail(
          error instanceof DOMException && error.name === "NotAllowedError"
            ? "Разрешите доступ к камере в настройках браузера и повторите сканирование."
            : "Не удалось открыть камеру.",
        );
      }
    }

    void start(video);
    return stop;
  }, [enabled, attachment]);

  return attachVideo;
}
