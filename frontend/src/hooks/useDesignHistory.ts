/** Historique d'un modèle en cours de modification (annuler / rétablir). */
"use client";

import { useCallback, useReducer } from "react";

import type { Design } from "@/lib/document-design";

const DEPTH = 100;

export interface HistoryState {
  past: Design[];
  present: Design;
  future: Design[];
  /** Geste en cours : ses étapes ne comptent que pour une. */
  gesture: string | null;
}

export type HistoryAction =
  | { type: "change"; change: (design: Design) => Design; gesture?: string }
  | { type: "undo" }
  | { type: "redo" };

export function historyReducer(state: HistoryState, action: HistoryAction): HistoryState {
  const { past, present, future } = state;
  if (action.type === "undo") {
    if (!past.length) return state;
    return {
      past: past.slice(0, -1),
      present: past[past.length - 1],
      future: [present, ...future],
      gesture: null,
    };
  }
  if (action.type === "redo") {
    if (!future.length) return state;
    return { past: [...past, present], present: future[0], future: future.slice(1), gesture: null };
  }
  const next = action.change(present);
  if (next === present) return state;
  if (action.gesture && action.gesture === state.gesture) {
    return { ...state, present: next, future: [] };
  }
  return {
    past: [...past, present].slice(-DEPTH),
    present: next,
    future: [],
    gesture: action.gesture ?? null,
  };
}

export function useDesignHistory(initial: Design) {
  const [state, dispatch] = useReducer(historyReducer, {
    past: [],
    present: initial,
    future: [],
    gesture: null,
  });
  const change = useCallback(
    (update: (design: Design) => Design, gesture?: string) =>
      dispatch({ type: "change", change: update, gesture }),
    [],
  );
  return {
    design: state.present,
    change,
    undo: useCallback(() => dispatch({ type: "undo" }), []),
    redo: useCallback(() => dispatch({ type: "redo" }), []),
    canUndo: state.past.length > 0,
    canRedo: state.future.length > 0,
  };
}
