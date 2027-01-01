/** Marchandises au sol de l'écran de connexion : tôles, briques, ciment. */
const SHEETS = ["#1763a0", "#1f7fc4", "#39a5de"];
const BRICKS = ["#c9622c", "#d9733a", "#b95525", "#e08447"];

const bricks = Array.from({ length: 8 }, (_, row) =>
  Array.from({ length: 5 }, (_, col) => ({
    row,
    col,
    x: 226 + col * 44,
    y: 262 - row * 21,
    fill: BRICKS[(row * 3 + col * 5) % 4],
  })),
)
  .flat()
  // Dernier rang entamé : la pile a déjà servi.
  .filter(({ row, col }) => row < 7 || (col > 0 && col < 4));

export function WarehouseGoods({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 660 330" aria-hidden="true">
      <ellipse cx="330" cy="306" rx="318" ry="17" fill="#000" opacity=".32" />

      {SHEETS.map((fill, index) => (
        <g key={fill} transform={`translate(${26 + index * 52} 0)`}>
          <path
            d="M0 298 30 70 76 84 62 122 82 150 62 212 74 238 56 306Z"
            fill={fill}
            stroke="#a9dcf8"
            strokeWidth="2.5"
            strokeLinejoin="round"
          />
          <path
            d="M18 301 45 76M36 303 60 81"
            stroke="#0d4a7c"
            strokeWidth="2"
            opacity=".55"
          />
        </g>
      ))}

      {bricks.map(({ row, col, x, y, fill }) => (
        <g key={`${row}-${col}`}>
          <rect x={x} y={y} width="41" height="18" rx="2" fill={fill} />
          <rect x={x} y={y} width="41" height="4" rx="2" fill="#ffc08a" opacity=".55" />
        </g>
      ))}
      <path
        d="M218 284H454V293H218ZM228 293H252V305H228ZM324 293H348V305H324ZM420 293H444V305H420Z"
        fill="#8f6233"
      />

      {[0, 1, 2, 3].map((index) => (
        <g
          key={index}
          transform={`translate(${index % 2 ? 478 : 470} ${262 - index * 41})`}
        >
          <path
            d="M6 0Q78-7 150 0 163 20 150 41 78 46 6 41-7 20 6 0Z"
            fill={index % 2 ? "#d8cdb8" : "#e9dfcc"}
            stroke="#a8987c"
            strokeWidth="1.5"
          />
          <path d="M38-2H118V43H38Z" fill="#1f7fc4" />
          <text x="78" y="27" textAnchor="middle" fontWeight="600" fontSize="16" fill="#fff">
            CIMENT
          </text>
        </g>
      ))}
    </svg>
  );
}
