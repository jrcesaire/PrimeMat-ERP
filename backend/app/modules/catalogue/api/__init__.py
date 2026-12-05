"""
Routeurs API du module Catalogue — produits, catégories, unités, tôles BAC,
disponibilité par établissement.
"""
from app.modules.catalogue.api import product_availability, products

routers = [products.router, product_availability.router]

__all__ = ["products", "product_availability", "routers"]