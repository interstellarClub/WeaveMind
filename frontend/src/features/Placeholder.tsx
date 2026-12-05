import { Construction, Sparkles } from "lucide-react";
import { useI18n } from "../lib/i18n";

export default function Placeholder({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  const { t } = useI18n();
  return (
    <div className="page placeholder-page">
      <div className="placeholder-card">
        <Construction size={28} />
        <p className="section-kicker">NEXT ITERATION</p>
        <h1>{t(title)}</h1>
        <p>{t(description)}</p>
        <span>
          <Sparkles size={15} />
          {t("后续阶段接入")}
        </span>
      </div>
    </div>
  );
}

