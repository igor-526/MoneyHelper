import type { RequestOptions, ApiClient, ApiRequest } from "@/types/ApiClient";

/** Заготовка: глаголы реализованы через единственный `request`, который переопределяет наследник. */
export abstract class BaseApiClient implements ApiClient {
  protected abstract request<T>(request: ApiRequest): Promise<T>;

  get<T>(path: string, options?: RequestOptions): Promise<T> {
    return this.request<T>({ ...options, method: "GET", path });
  }

  post<T>(path: string, body?: unknown, options?: RequestOptions): Promise<T> {
    return this.request<T>({ ...options, method: "POST", path, body });
  }

  put<T>(path: string, body?: unknown, options?: RequestOptions): Promise<T> {
    return this.request<T>({ ...options, method: "PUT", path, body });
  }

  patch<T>(path: string, body?: unknown, options?: RequestOptions): Promise<T> {
    return this.request<T>({ ...options, method: "PATCH", path, body });
  }

  delete<T>(path: string, options?: RequestOptions): Promise<T> {
    return this.request<T>({ ...options, method: "DELETE", path });
  }
}
