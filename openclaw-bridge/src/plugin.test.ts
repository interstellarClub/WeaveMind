import { describe, expect, it } from "vitest";

import {
  mediaAttachments,
  parseQQCommand,
  textFromQQBody,
} from "./plugin.js";

describe("QQ media parsing", () => {
  it("parses images and video paths from OpenClaw cleaned bodies", () => {
    const body = [
      "产品海报",
      "- Images: /Users/demo/.openclaw/media/qqbot/downloads/a.jpg, /Users/demo/.openclaw/media/qqbot/downloads/b.png",
      "[Attachment: /Users/demo/.openclaw/media/qqbot/downloads/demo.mp4]",
    ].join("\n");

    expect(textFromQQBody(body)).toBe("产品海报");
    expect(mediaAttachments(body)).toEqual([
      {
        media_id: "0:a.jpg",
        media_type: "image",
        filename: "a.jpg",
        mime_type: "image/jpeg",
        temporary_ref: "/Users/demo/.openclaw/media/qqbot/downloads/a.jpg",
      },
      {
        media_id: "1:b.png",
        media_type: "image",
        filename: "b.png",
        mime_type: "image/png",
        temporary_ref: "/Users/demo/.openclaw/media/qqbot/downloads/b.png",
      },
      {
        media_id: "2:demo.mp4",
        media_type: "video",
        filename: "demo.mp4",
        mime_type: "video/mp4",
        temporary_ref: "/Users/demo/.openclaw/media/qqbot/downloads/demo.mp4",
      },
    ]);
  });

  it("keeps ASR text while removing media metadata", () => {
    const body = [
      "- Voice: /Users/demo/.openclaw/media/qqbot/downloads/voice.wav",
      "- ASR: 记录一个关于知识管理的新想法",
    ].join("\n");
    expect(textFromQQBody(body)).toBe("记录一个关于知识管理的新想法");
    expect(mediaAttachments(body)[0]?.media_type).toBe("audio");
  });

  it("removes OpenClaw attachment notices and ignores their synthetic fallback path", () => {
    const imagePath =
      "/Users/demo/.openclaw/media/qqbot/downloads/photo.jpg";
    const body = [
      `[Image attachment not analyzed: no image-understanding model  [{"media_id":"0:photo.jpg","temporary_ref":"${imagePath}"}]`,
      `- Images: ${imagePath}`,
      `[Attachment: /Users/demo/.openclaw/workspace/media/inbound/input-photo.jpg (image/jpeg)]`,
    ].join("\n");

    expect(textFromQQBody(body)).toBe("");
    expect(mediaAttachments(body)).toEqual([
      {
        media_id: "0:photo.jpg",
        media_type: "image",
        filename: "photo.jpg",
        mime_type: "image/jpeg",
        temporary_ref: imagePath,
      },
    ]);
  });
});

describe("parseQQCommand", () => {
  it("parses Chinese expand and deep commands", () => {
    expect(parseQQCommand("::发散 知识管理")).toEqual({
      kind: "command",
      action: "expand",
      targets: ["知识管理"],
    });
    expect(parseQQCommand("::深化 关系质量")).toEqual({
      kind: "command",
      action: "deepen",
      targets: ["关系质量"],
    });
  });

  it("splits fusion targets", () => {
    expect(parseQQCommand("::融合 知识管理、关系质量")).toEqual({
      kind: "command",
      action: "fusion",
      targets: ["知识管理", "关系质量"],
    });
  });

  it("parses research workflow commands", () => {
    expect(parseQQCommand("::研究 关系质量")).toEqual({
      kind: "command",
      action: "research",
      targets: ["关系质量"],
    });
  });

  it("returns a hint for unsupported commands", () => {
    expect(parseQQCommand("::删除 知识管理")).toEqual({
      kind: "unknown",
      reply:
        "不存在相应操作。可用操作：::发散、::深化、::批判、::融合、::研究。",
    });
  });

  it("ignores ordinary messages", () => {
    expect(parseQQCommand("记录一个普通想法")).toBeNull();
  });
});
