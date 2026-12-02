import { useLocation, useNavigate } from "react-router";
import { useParking } from "./useParking.tsx";

/** The lot's name; a dropdown to switch lots when there is more than one. Keeps the current page (overview / map). */
export function LotSwitcher({ className = "" }: { className?: string }) {
  const { lotId, lots, layout } = useParking();
  const navigate = useNavigate();
  const { pathname } = useLocation();

  if (lots.length <= 1) return <p className={className}>{layout?.name ?? "Smart parking"}</p>;

  const subpage = pathname.split("/").slice(2).join("/");
  return (
    <select
      aria-label="Parking lot"
      value={lotId}
      onChange={(e) => navigate(`/${e.target.value}${subpage ? `/${subpage}` : ""}`)}
      className={`-ml-1 max-w-full cursor-pointer truncate rounded-lg bg-transparent py-0.5 pr-6 pl-1 hover:bg-zinc-100 ${className}`}
    >
      {lots.map((l) => (
        <option key={l.id} value={l.id}>
          {l.layout.name}
        </option>
      ))}
    </select>
  );
}
