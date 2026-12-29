import { QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { type ReactNode, useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiClientProvider, ApiError } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { DESKTOP_QUERY } from "@/hooks/useIsMobile";
import { ToastContext } from "@/hooks/useToast";
import { type FakeHandler, FakeApiClient } from "@/test/FakeApiClient";
import { setMedia } from "@/test/matchMedia";
import { createToastSpy } from "@/test/toastSpy";
import { QrReceiptScanner } from "./QrReceiptScanner";

const decode = vi.hoisted(() => vi.fn());
vi.mock("jsqr", () => ({ default: decode }));

const QR_RAW = "t=20260301T0012&s=120.00&fn=1234567890123456&i=001&fp=002&n=1";
const QR_RECEIPT = {
  receipt_at: "2026-03-01T00:12:00",
  receipt_total: "120.00",
  currency: "RUB",
  fn: "1234567890123456",
  i: "001",
  fp: "002",
  n: 1,
};
const VALIDATE_PATH = "/api/workspaces/workspace-1/transactions/ai/qr/validate";

const getUserMedia = vi.fn();

function streamFixture() {
  const tracks = Array.from({ length: 2 }, () =>
    Object.assign(new EventTarget(), { stop: vi.fn() }),
  );
  const stream = { getTracks: () => tracks, getVideoTracks: () => tracks };
  return { stream, tracks };
}

type StreamFixture = ReturnType<typeof streamFixture>;

function grantCamera() {
  const fixture = streamFixture();
  getUserMedia.mockResolvedValueOnce(fixture.stream);
  return fixture;
}

function expectStopped({ tracks }: StreamFixture) {
  tracks.forEach((track) => expect(track.stop).toHaveBeenCalledTimes(1));
}

function renderScanner(handler: FakeHandler = () => QR_RECEIPT) {
  const api = new FakeApiClient(handler);
  const toast = createToastSpy();
  const client = createQueryClient(toast);
  const onValidated = vi.fn();
  function Host() {
    const [open, setOpen] = useState(true);
    return open ? (
      <QrReceiptScanner onClose={() => setOpen(false)} onValidated={onValidated} />
    ) : null;
  }
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>
      <ApiClientProvider client={api}>
        <WorkspaceContext.Provider value="workspace-1">
          <ToastContext.Provider value={toast}>{children}</ToastContext.Provider>
        </WorkspaceContext.Provider>
      </ApiClientProvider>
    </QueryClientProvider>
  );
  render(<Host />, { wrapper });
  return { api, toast, onValidated };
}

async function findStreamingVideo({ stream }: StreamFixture) {
  const video = await screen.findByLabelText<HTMLVideoElement>("Изображение с камеры");
  await waitFor(() => expect(video.srcObject).toBe(stream));
  return video;
}

async function settle() {
  await act(() => new Promise((resolve) => setTimeout(resolve, 50)));
}

beforeEach(() => {
  vi.stubGlobal("isSecureContext", true);
  vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) =>
    window.setTimeout(() => callback(performance.now()), 20),
  );
  vi.stubGlobal("cancelAnimationFrame", (handle: number) => window.clearTimeout(handle));
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: { getUserMedia },
  });
  decode.mockReturnValue(null);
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

describe.each([
  { mode: "Modal", desktop: true, container: ".ant-modal" },
  { mode: "Drawer", desktop: false, container: ".ant-drawer" },
])("QrReceiptScanner в $mode", ({ desktop, container }) => {
  beforeEach(() => setMedia(DESKTOP_QUERY, desktop));

  it("запускает камеру внутри окна и освобождает её при закрытии", async () => {
    const camera = grantCamera();
    renderScanner();
    await waitFor(() => expect(getUserMedia).toHaveBeenCalledTimes(1));
    const video = await findStreamingVideo(camera);
    expect(video.closest(container)).not.toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "Отмена" }));
    expectStopped(camera);
    expect(video.srcObject).toBeNull();
  });

  it("переносит камеру на новый элемент video при смене разметки", async () => {
    const first = grantCamera();
    const second = grantCamera();
    renderScanner();
    const previous = await findStreamingVideo(first);

    act(() => setMedia(DESKTOP_QUERY, !desktop));
    const next = await findStreamingVideo(second);
    expect(next).not.toBe(previous);
    expect(next.closest(container)).toBeNull();
    expectStopped(first);
    expect(previous.srcObject).toBeNull();
    expect(getUserMedia).toHaveBeenCalledTimes(2);
  });

  it("останавливает поток, полученный после смены разметки", async () => {
    const late = streamFixture();
    let grantLate: (value: typeof late.stream) => void = () => {};
    getUserMedia.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          grantLate = resolve;
        }),
    );
    const current = grantCamera();
    renderScanner();
    await waitFor(() => expect(getUserMedia).toHaveBeenCalledTimes(1));

    act(() => setMedia(DESKTOP_QUERY, !desktop));
    const video = await findStreamingVideo(current);
    await act(async () => grantLate(late.stream));
    expectStopped(late);
    current.tracks.forEach((track) => expect(track.stop).not.toHaveBeenCalled());
    expect(video.srcObject).toBe(current.stream);
  });

  it("останавливает камеру до единственного запроса и не включает её снова", async () => {
    const camera = grantCamera();
    const stoppedBeforeRequest: boolean[] = [];
    let finishValidation: (value: unknown) => void = () => {};
    const { api, onValidated } = renderScanner(() => {
      stoppedBeforeRequest.push(camera.tracks.every((track) => track.stop.mock.calls.length === 1));
      return new Promise((resolve) => {
        finishValidation = resolve;
      });
    });
    const video = await findStreamingVideo(camera);

    decode.mockReturnValue({ data: QR_RAW });
    await waitFor(() => expect(api.requests).toHaveLength(1));
    expect(stoppedBeforeRequest).toEqual([true]);
    expect(video.srcObject).toBeNull();
    expect(api.requests[0]?.path).toBe(VALIDATE_PATH);
    expect(api.requests[0]?.body).toEqual({ qrraw: QR_RAW });

    act(() => setMedia(DESKTOP_QUERY, !desktop));
    await act(async () => finishValidation(QR_RECEIPT));
    await waitFor(() => expect(onValidated).toHaveBeenCalledExactlyOnceWith(QR_RAW, QR_RECEIPT));
    act(() => setMedia(DESKTOP_QUERY, desktop));
    await settle();
    expect(getUserMedia).toHaveBeenCalledTimes(1);
    expect(api.requests).toHaveLength(1);
  });

  it("показывает ошибку проверки и запускает камеру по кнопке повтора", async () => {
    const first = grantCamera();
    const second = grantCamera();
    const { toast } = renderScanner(() => {
      throw new ApiError({ kind: "validation", status: 400 });
    });
    await findStreamingVideo(first);

    decode.mockReturnValueOnce({ data: QR_RAW });
    const message = "QR-код российского чека прихода некорректен.";
    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(toast.error).toHaveBeenCalledWith(message);
    expectStopped(first);
    await settle();
    expect(getUserMedia).toHaveBeenCalledTimes(1);

    await userEvent.click(screen.getByRole("button", { name: "Сканировать снова" }));
    await findStreamingVideo(second);
    expect(getUserMedia).toHaveBeenCalledTimes(2);
  });

  it("показывает ошибку камеры и запускает её повторно", async () => {
    getUserMedia.mockRejectedValueOnce(new DOMException("denied", "NotAllowedError"));
    const camera = grantCamera();
    const { toast } = renderScanner();
    const denied = "Разрешите доступ к камере в настройках браузера и повторите сканирование.";
    expect(await screen.findByText(denied)).toBeInTheDocument();
    expect(toast.error).toHaveBeenCalledWith(denied);

    await userEvent.click(screen.getByRole("button", { name: "Сканировать снова" }));
    await findStreamingVideo(camera);

    act(() => camera.tracks[0]?.dispatchEvent(new Event("ended")));
    expectStopped(camera);
    expect(
      await screen.findByText("Доступ к камере прерван. Повторите сканирование."),
    ).toBeInTheDocument();
  });
});
