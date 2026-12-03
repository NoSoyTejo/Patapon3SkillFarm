import React from "react";

interface PanelProps {
  title: string;
  expand?: boolean;
  rightSlot?: React.ReactNode;
  children: React.ReactNode;
}

export const Panel: React.FC<PanelProps> = React.memo(
  ({ title, expand = false, rightSlot, children }) => (
    <section
      aria-label={title}
      className={`patapon-panel flex flex-col overflow-hidden rounded-lg border border-[#6e4724] bg-[#f1dfae] shadow-[0_6px_18px_rgba(0,0,0,0.34)] ${
        expand ? "min-h-0 flex-1" : ""
      }`}
    >
      <div
        className="patapon-panel-header flex items-center justify-between gap-2 border-b border-[#442913] px-3.5 py-2 text-[#fff4d4]"
        style={{
          background: "linear-gradient(180deg, #684323 0%, #53341a 100%)",
        }}
      >
        <h2 className="patapon-panel-title m-0 font-display text-[15px] font-bold tracking-[0.06em] uppercase">
          {title}
        </h2>
        {rightSlot}
      </div>
      <div className="patapon-panel-body flex flex-1 flex-col p-3.5 text-[#3a2210]">
        {children}
      </div>
    </section>
  )
);
