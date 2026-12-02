export async function forwardMedia(
  baseUrl: string,
  token: string,
  file: Blob,
  filename: string,
  note = "",
  privacyLevel = "L1",
): Promise<Record<string, unknown>> {
  const form = new FormData();
  form.set("file", file, filename);
  form.set("note", note);
  form.set("privacy_level", privacyLevel);
  const response = await fetch(
    `${baseUrl.replace(/\/$/, "")}/api/v1/sources/upload`,
    {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      body: form,
    },
  );
  if (!response.ok) {
    throw new Error(`Media forward failed: ${response.status}`);
  }
  return (await response.json()) as Record<string, unknown>;
}

