/**
 * Paramètres — création et modification d'un modèle de devis.
 *
 * `vierge` et les modèles fournis (`modele_1`…) servent de point de départ à un nouveau
 * modèle ; `perso_<id>` modifie un modèle de l'entreprise.
 */
"use client";

import { useParams } from "next/navigation";

import { DocumentEditor } from "@/components/document-editor/document-editor";

export default function DocumentTemplatePage() {
  const { key } = useParams<{ key: string }>();
  return <DocumentEditor key={key} templateKey={key} />;
}
