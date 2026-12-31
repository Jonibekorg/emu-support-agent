/** The documents of the admin. See the top of backend/app/api/documents.py. */

import { adminRequest } from "./admin";

export type AdminDocument = {
  id: number;
  name: string;
  source_type: "pdf" | "text" | "url";
  source_url: string | null;
  status: "processing" | "ready" | "failed";
  error: string | null;
  passages: number;
  created_at: string;
};

export type Added = { id: number; name: string; is_new: boolean };

export async function listDocuments(): Promise<AdminDocument[]> {
  return (await (await adminRequest("/documents")).json()).documents;
}

/** A PDF or a text. The backend looks at the content, not at the file name. */
export async function addFile(name: string, content: Blob): Promise<Added> {
  const path = `/documents/file?name=${encodeURIComponent(name)}`;
  return (await adminRequest(path, { method: "POST", body: content })).json();
}

export async function addWebPage(url: string): Promise<Added> {
  const response = await adminRequest("/documents/url", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url }),
  });
  return response.json();
}

export async function deleteDocument(id: number): Promise<void> {
  await adminRequest(`/documents/${id}`, { method: "DELETE" });
}
