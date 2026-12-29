import { act, render, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { useReceiptCamera } from "./useReceiptCamera";

const decode = vi.hoisted(() => vi.fn());
vi.mock("jsqr", () => ({ default: decode }));

const qrraw = "t=20260301T0012&s=120.00&fn=1234567890123456&i=001&fp=002&n=1";
const getUserMedia = vi.fn();
const requestFrame = vi.fn<(callback: FrameRequestCallback) => number>(() => 7);
const cancelFrame = vi.fn();

function streamFixture() {
  const tracks = Array.from({ length: 2 }, () =>
    Object.assign(new EventTarget(), { stop: vi.fn() }),
  );
  const stream = { getTracks: () => tracks, getVideoTracks: () => tracks };
  return { stream, tracks };
}

function renderScanner(initialVideo: string | null = "first") {
  const onRead = vi.fn();
  const onError = vi.fn();
  function Scanner({ videoKey }: { videoKey: string | null }) {
    const videoRef = useReceiptCamera(true, onRead, onError);
    return videoKey ? <video key={videoKey} ref={videoRef} muted playsInline /> : null;
  }
  const view = render(<Scanner videoKey={initialVideo} />);
  const showVideo = (videoKey: string | null) => view.rerender(<Scanner videoKey={videoKey} />);
  return { onRead, onError, showVideo, ...view };
}

beforeEach(() => {
  vi.stubGlobal("isSecureContext", true);
  vi.stubGlobal("requestAnimationFrame", requestFrame);
  vi.stubGlobal("cancelAnimationFrame", cancelFrame);
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: { getUserMedia },
  });
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
  vi.spyOn(HTMLVideoElement.prototype, "videoWidth", "get").mockReturnValue(2);
  vi.spyOn(HTMLVideoElement.prototype, "videoHeight", "get").mockReturnValue(2);
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    drawImage: vi.fn(),
    getImageData: () => ({ data: new Uint8ClampedArray(16) }),
  } as unknown as CanvasRenderingContext2D);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  vi.resetAllMocks();
  Reflect.deleteProperty(navigator, "mediaDevices");
});

it("запрашивает заднюю камеру без звука и выключает все дорожки до передачи строки", async () => {
  const { stream, tracks } = streamFixture();
  getUserMedia.mockResolvedValue(stream);
  decode.mockReturnValue({ data: qrraw });
  const { container, onRead } = renderScanner();
  const video = container.querySelector("video");
  expect(video).toHaveAttribute("playsinline");
  await waitFor(() => expect(requestFrame).toHaveBeenCalledTimes(1));
  expect(getUserMedia).toHaveBeenCalledWith({
    video: { facingMode: { ideal: "environment" } },
    audio: false,
  });
  expect(video?.srcObject).toBe(stream);
  onRead.mockImplementation(() =>
    tracks.forEach((track) => expect(track.stop).toHaveBeenCalledTimes(1)),
  );
  const frame = requestFrame.mock.calls[0]?.[0];
  act(() => {
    frame?.(0);
    frame?.(150);
  });
  expect(decode).toHaveBeenCalledTimes(1);
  expect(onRead).toHaveBeenCalledExactlyOnceWith(qrraw);
  expect(video?.srcObject).toBeNull();
  expect(cancelFrame).toHaveBeenCalledWith(7);
});

it("выключает камеру при размонтировании", async () => {
  const { stream, tracks } = streamFixture();
  getUserMedia.mockResolvedValue(stream);
  const { unmount } = renderScanner();
  await waitFor(() => expect(requestFrame).toHaveBeenCalled());
  unmount();
  tracks.forEach((track) => expect(track.stop).toHaveBeenCalledTimes(1));
});

it("останавливает поток, полученный после выхода из сканера", async () => {
  const { stream, tracks } = streamFixture();
  let grantCamera: (value: typeof stream) => void = () => {};
  getUserMedia.mockImplementation(
    () =>
      new Promise((resolve) => {
        grantCamera = resolve;
      }),
  );
  const { unmount, onRead } = renderScanner();
  await waitFor(() => expect(getUserMedia).toHaveBeenCalledTimes(1));
  unmount();
  await act(async () => grantCamera(stream));
  tracks.forEach((track) => expect(track.stop).toHaveBeenCalledTimes(1));
  expect(requestFrame).not.toHaveBeenCalled();
  expect(onRead).not.toHaveBeenCalled();
});

it("сообщает об отзыве доступа к камере", async () => {
  const { stream, tracks } = streamFixture();
  getUserMedia.mockResolvedValue(stream);
  const { onError } = renderScanner();
  await waitFor(() => expect(requestFrame).toHaveBeenCalled());
  act(() => tracks[0]?.dispatchEvent(new Event("ended")));
  tracks.forEach((track) => expect(track.stop).toHaveBeenCalledTimes(1));
  expect(onError).toHaveBeenCalledWith("Доступ к камере прерван. Повторите сканирование.");
});

it("сообщает об отказе в доступе к камере", async () => {
  getUserMedia.mockRejectedValue(new DOMException("Permissions denied", "NotAllowedError"));
  const { onError, onRead } = renderScanner();
  await waitFor(() =>
    expect(onError).toHaveBeenCalledWith(
      "Разрешите доступ к камере в настройках браузера и повторите сканирование.",
    ),
  );
  expect(onRead).not.toHaveBeenCalled();
});

it("сообщает о недоступной камере один раз", () => {
  vi.stubGlobal("isSecureContext", false);
  const { onError } = renderScanner();
  expect(onError).toHaveBeenCalledExactlyOnceWith(
    "Камера недоступна. Откройте приложение по HTTPS в браузере с доступом к камере.",
  );
  expect(getUserMedia).not.toHaveBeenCalled();
});

it("запускает камеру при отложенном монтировании video", async () => {
  const { stream } = streamFixture();
  getUserMedia.mockResolvedValue(stream);
  const { container, showVideo } = renderScanner(null);
  await act(() => vi.dynamicImportSettled());
  expect(getUserMedia).not.toHaveBeenCalled();

  showVideo("first");
  await waitFor(() => expect(requestFrame).toHaveBeenCalledTimes(1));
  expect(getUserMedia).toHaveBeenCalledTimes(1);
  expect(container.querySelector("video")?.srcObject).toBe(stream);
});

it("переносит камеру на новый video и освобождает поток удалённого элемента", async () => {
  const first = streamFixture();
  const second = streamFixture();
  getUserMedia.mockResolvedValueOnce(first.stream).mockResolvedValueOnce(second.stream);
  const { container, showVideo } = renderScanner();
  await waitFor(() => expect(requestFrame).toHaveBeenCalledTimes(1));
  const previous = container.querySelector("video");

  showVideo("second");
  first.tracks.forEach((track) => expect(track.stop).toHaveBeenCalledTimes(1));
  expect(previous?.srcObject).toBeNull();
  await waitFor(() => expect(requestFrame).toHaveBeenCalledTimes(2));
  const next = container.querySelector("video");
  expect(next).not.toBe(previous);
  expect(next?.srcObject).toBe(second.stream);

  showVideo(null);
  second.tracks.forEach((track) => expect(track.stop).toHaveBeenCalledTimes(1));
  expect(next?.srcObject).toBeNull();
  expect(getUserMedia).toHaveBeenCalledTimes(2);
});
