import { useQuery } from "@tanstack/react-query";
import { Download, FileText, Image, Library, Music2, Video } from "lucide-react";

import { api } from "../api/client";
import type { MaterialAssetRecord } from "../types";

const mediaIcons = {
  image: Image,
  audio: Music2,
  video: Video,
  document: FileText,
  file: Library,
};

function formatBytes(size: number) {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

function MaterialCard({ material }: { material: MaterialAssetRecord }) {
  const Icon = mediaIcons[material.media_type as keyof typeof mediaIcons] ?? Library;
  return (
    <article className="panel material-card">
      <a className="material-preview" href={material.url} rel="noreferrer" target="_blank">
        {material.media_type === "image" ? (
          <img alt={material.filename} src={material.url} />
        ) : (
          <Icon size={32} />
        )}
      </a>
      <div className="material-card-copy">
        <span>{material.media_type}</span>
        <strong title={material.filename}>{material.filename}</strong>
        <small>{material.mime_type} · {formatBytes(material.size)}</small>
      </div>
      <a
        aria-label={`打开 ${material.filename}`}
        className="material-download"
        href={material.url}
        rel="noreferrer"
        target="_blank"
      >
        <Download size={15} />
      </a>
    </article>
  );
}

export default function Materials() {
  const materials = useQuery({
    queryKey: ["materials"],
    queryFn: api.materials,
    refetchInterval: 5_000,
  });
  return (
    <div className="page materials-page">
      <header className="page-header">
        <div>
          <p className="section-kicker">LOCAL MATERIAL LIBRARY</p>
          <h1>素材库</h1>
          <p>图片、音视频和原始文档集中保存在这里；文字内容才进入知识节点。</p>
        </div>
        <span className="count-badge">{materials.data?.length ?? 0} 个素材</span>
      </header>
      <div className="material-library-grid">
        {(materials.data ?? []).map((material) => (
          <MaterialCard key={material.material_id} material={material} />
        ))}
      </div>
      {(materials.data?.length ?? 0) === 0 && (
        <section className="panel empty-material-library">
          <Library size={30} />
          <h2>素材库还是空的</h2>
          <p>从图谱的“新建灵感”上传图片、语音、视频或文档后，原始素材会出现在这里。</p>
        </section>
      )}
    </div>
  );
}
