/**
 * Lampe d'entrepôt de l'écran de connexion, allumée en tirant son cordon.
 *
 * Le cordon est un vrai bouton : il se tire, se clique et s'actionne au
 * clavier. Son ressort et le balancement de la lampe sont calculés image par
 * image hors de React, et la boucle s'arrête dès que tout est immobile.
 */
"use client";

import { useCallback, useEffect, useRef } from "react";

import styles from "./login-scene.module.css";

/** Course du cordon, en unités du dessin, qui bascule la lampe. */
const TRIGGER = 24;
const SHADE =
  "M176 152H224C232 190 318 196 340 268C300 280 100 280 60 268C82 196 168 190 176 152Z";
const RIM = "M60 268C100 280 300 280 340 268V274C300 287 100 287 60 274Z";

interface PullLampProps {
  lit: boolean;
  onToggle: () => void;
  /** Le cordon est lâché : le moment de placer le curseur dans le formulaire. */
  onRelease: () => void;
  /** Change à chaque refus de connexion : la lampe oscille. */
  shakes: number;
}

export function PullLamp({ lit, onToggle, onRelease, shakes }: PullLampProps) {
  const svgRef = useRef<SVGSVGElement>(null);
  const headRef = useRef<SVGGElement>(null);
  const cordRef = useRef<SVGGElement>(null);
  const stringRef = useRef<SVGPathElement>(null);
  const handleRef = useRef<SVGGElement>(null);
  const frame = useRef(0);
  const grab = useRef<{ x: number; y: number; scale: number; done: boolean } | null>(null);
  const motion = useRef({ x: 0, y: 0, vx: 0, vy: 0, angle: 0, spin: 0 });

  const draw = useCallback(() => {
    const { x, y, angle } = motion.current;
    const swing = `rotate(${angle.toFixed(3)} 200 -700)`;
    headRef.current?.setAttribute("transform", swing);
    cordRef.current?.setAttribute("transform", swing);
    stringRef.current?.setAttribute(
      "d",
      `M280 276Q${280 + x * 0.35} ${337 + y * 0.5} ${280 + x} ${398 + y}`,
    );
    handleRef.current?.setAttribute(
      "transform",
      `translate(${x} ${y}) rotate(${-x * 0.35} 280 398)`,
    );
  }, []);

  const animate = useCallback(() => {
    if (frame.current || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const step = () => {
      const m = motion.current;
      if (!grab.current) {
        m.vx = (m.vx - m.x * 0.09) * 0.9;
        m.vy = (m.vy - m.y * 0.16) * 0.8;
        m.x += m.vx;
        m.y += m.vy;
      }
      m.spin = (m.spin - m.angle * 0.012) * 0.972;
      m.angle += m.spin;
      const moving =
        grab.current !== null ||
        Math.abs(m.x) + Math.abs(m.y) + Math.abs(m.vx) + Math.abs(m.vy) > 0.08 ||
        Math.abs(m.angle) + Math.abs(m.spin) > 0.003;
      if (!moving) motion.current = { x: 0, y: 0, vx: 0, vy: 0, angle: 0, spin: 0 };
      draw();
      frame.current = moving ? requestAnimationFrame(step) : 0;
    };
    frame.current = requestAnimationFrame(step);
  }, [draw]);

  useEffect(
    () => () => {
      cancelAnimationFrame(frame.current);
      frame.current = 0;
    },
    [],
  );

  useEffect(() => {
    if (!shakes) return;
    motion.current.spin += 0.16;
    animate();
  }, [shakes, animate]);

  const press = () => {
    motion.current.vy = 9;
    motion.current.spin += 0.05;
    animate();
    onToggle();
    onRelease();
  };

  const release = (cancelled: boolean) => {
    const current = grab.current;
    if (!current) return;
    grab.current = null;
    animate();
    if (current.done) onRelease();
    else if (!cancelled) press();
  };

  return (
    <svg ref={svgRef} className={styles.lamp} viewBox="0 0 400 480">
      <defs>
        <linearGradient id="lamp-enamel" x1="0" x2="1">
          <stop offset="0" stopColor="#0f4d80" />
          <stop offset=".34" stopColor="#2f97d6" />
          <stop offset=".62" stopColor="#1a72b3" />
          <stop offset="1" stopColor="#0b3a63" />
        </linearGradient>
        <linearGradient id="lamp-enamel-off" x1="0" x2="1">
          <stop offset="0" stopColor="#0d1a2b" />
          <stop offset=".34" stopColor="#22374f" />
          <stop offset="1" stopColor="#0a1422" />
        </linearGradient>
        <linearGradient
          id="lamp-beam"
          x1="0"
          x2="0"
          y1="272"
          y2="1250"
          gradientUnits="userSpaceOnUse"
        >
          <stop offset="0" stopColor="#ffdda3" stopOpacity=".5" />
          <stop offset=".35" stopColor="#ffc677" stopOpacity=".17" />
          <stop offset="1" stopColor="#ffb454" stopOpacity="0" />
        </linearGradient>
        <radialGradient id="lamp-halo">
          <stop offset="0" stopColor="#fff1d2" />
          <stop offset=".22" stopColor="#ffd58f" stopOpacity=".75" />
          <stop offset="1" stopColor="#ffb454" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="lamp-wood" x1="0" x2="1">
          <stop offset="0" stopColor="#c75f10" />
          <stop offset=".4" stopColor="#ff9a42" />
          <stop offset="1" stopColor="#b9560c" />
        </linearGradient>
        <filter id="lamp-blur" x="-20%" width="140%" y="-5%" height="110%">
          <feGaussianBlur stdDeviation="9" />
        </filter>
      </defs>

      <g ref={headRef} aria-hidden="true">
        <path
          className={styles.glow}
          d="M72 274H328L900 1250H-500Z"
          fill="url(#lamp-beam)"
          filter="url(#lamp-blur)"
        />
        <path d="M200-700V118" stroke="#26364b" strokeWidth="5" />
        <rect x="183" y="108" width="34" height="38" rx="5" fill="#33465f" />
        <rect x="176" y="140" width="48" height="12" rx="4" fill="#4b6080" />
        <ellipse className={styles.glow} cx="200" cy="285" rx="190" ry="92" fill="url(#lamp-halo)" />
        <ellipse cx="200" cy="270" rx="140" ry="17" fill="#16263a" />
        <ellipse className={styles.glow} cx="200" cy="270" rx="137" ry="15" fill="#fff3d6" />
        <circle cx="200" cy="268" r="27" fill="#3b4c63" />
        <circle className={styles.glow} cx="200" cy="270" r="28" fill="#fffaf0" />
        <path d={SHADE} fill="url(#lamp-enamel-off)" />
        <path className={styles.glow} d={SHADE} fill="url(#lamp-enamel)" />
        <path d={RIM} fill="#8ea2ba" opacity=".55" />
        <path className={styles.glow} d={RIM} fill="#fff" />
      </g>

      <g
        ref={cordRef}
        className={styles.cord}
        role="button"
        tabIndex={0}
        aria-pressed={lit}
        aria-label={lit ? "Éteindre la lampe" : "Allumer la lampe pour se connecter"}
        onPointerDown={(event) => {
          if (event.button !== 0) return;
          event.preventDefault();
          event.currentTarget.setPointerCapture(event.pointerId);
          const width = svgRef.current?.getBoundingClientRect().width || 400;
          grab.current = {
            x: event.clientX,
            y: event.clientY,
            scale: 400 / width,
            done: false,
          };
          animate();
        }}
        onPointerMove={(event) => {
          const current = grab.current;
          if (!current) return;
          const dx = (event.clientX - current.x) * current.scale;
          const dy = (event.clientY - current.y) * current.scale;
          const m = motion.current;
          // Le cordon résiste de plus en plus au lieu de buter net.
          m.x = Math.max(-46, Math.min(46, dx * 0.6));
          m.y = 62 * (1 - Math.exp(-Math.max(0, dy) / 62));
          if (m.y > TRIGGER && !current.done) {
            current.done = true;
            m.spin += dx > 0 ? 0.07 : -0.07;
            onToggle();
          }
        }}
        onPointerUp={() => release(false)}
        onPointerCancel={() => release(true)}
        onKeyDown={(event) => {
          if (event.key !== "Enter" && event.key !== " ") return;
          event.preventDefault();
          event.stopPropagation();
          if (!event.repeat) press();
        }}
      >
        <rect x="248" y="270" width="64" height="205" fill="transparent" />
        <path ref={stringRef} d="M280 276V398" stroke="#c9b48d" strokeWidth="3" fill="none" />
        <g ref={handleRef}>
          <path d="M272 398H288L293 436C293 447 267 447 267 436Z" fill="url(#lamp-wood)" />
          <rect x="273" y="392" width="14" height="8" rx="2" fill="#dfc697" />
          <rect
            className={styles.cordFocus}
            x="258"
            y="384"
            width="44"
            height="70"
            rx="8"
            fill="none"
            stroke="#ffc677"
            strokeWidth="3"
          />
        </g>
      </g>
    </svg>
  );
}
