/**
 * Création / édition d'un produit : la fiche s'ouvre dans une fenêtre, avec le
 * catalogue en arrière-plan.
 */
import { ProductFormScreen } from "@/components/catalogue/product-form/product-form-screen";

import CataloguePage from "../page";

export default function NewProductPage() {
  return (
    <>
      <CataloguePage />
      <ProductFormScreen />
    </>
  );
}
