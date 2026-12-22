export type ApiErrorKind =
  | "validation"
  | "unauthorized"
  | "forbidden"
  | "not_found"
  | "conflict"
  | "server"
  | "network"
  | "timeout"
  | "unknown";

export type FieldErrors = Record<string, string[]>;

export interface ApiErrorInit {
  kind: ApiErrorKind;
  status: number | null;
  detail?: string | null;
  fieldErrors?: FieldErrors;
}
