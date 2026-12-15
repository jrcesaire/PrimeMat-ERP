"""
Service Stock — niveaux, réservations et mouvements.

- ``get_available_stock`` : stock disponible par produit
- ``reserve`` / ``release`` : réservation pour commande
- ``record_movement`` : entrée / sortie / transfert / ajustement
"""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.events import event_bus
from app.modules.stock.models.inventory import (
    StockLevel,
    StockMovement,
    StockReservation,
)

logger = logging.getLogger(__name__)


class StockService:
    """Service du module Stock."""

    def __init__(self, session: AsyncSession):
        self.session = session

    # ------------------------------------------------------------------ #
    # Lecture
    # ------------------------------------------------------------------ #
    async def get_available_stock(
        self, product_id: int, warehouse_id: int | None = None
    ) -> float:
        """Stock disponible = réel − réservé, tous entrepôts ou un seul."""
        stmt = select(StockLevel).where(StockLevel.product_id == product_id)
        if warehouse_id:
            stmt = stmt.where(StockLevel.warehouse_id == warehouse_id)
        result = await self.session.execute(stmt)
        levels = result.scalars().all()
        return sum(level.available for level in levels)

    async def get_or_create_level(
        self, warehouse_id: int, product_id: int
    ) -> StockLevel:
        """Récupère ou crée la ligne de niveau de stock (tenant hérité)."""
        result = await self.session.execute(
            select(StockLevel).where(
                StockLevel.warehouse_id == warehouse_id,
                StockLevel.product_id == product_id,
            )
        )
        level = result.scalars().first()
        if level is None:
            from app.modules.stock.models.inventory import Warehouse

            warehouse = await self.session.get(Warehouse, warehouse_id)
            if warehouse is None:
                raise ValueError(f"Entrepôt {warehouse_id} introuvable")
            level = StockLevel(
                warehouse_id=warehouse_id,
                product_id=product_id,
                company_id=warehouse.company_id,
            )
            self.session.add(level)
            await self.session.flush()
        return level

    # ------------------------------------------------------------------ #
    # Réservations
    # ------------------------------------------------------------------ #
    async def reserve(
        self,
        product_id: int,
        quantity: float,
        warehouse_id: int,
        order_id: int | None = None,
        *,
        commit: bool = True,
    ) -> float:
        """
        Réserve du stock pour une commande. Retourne la quantité réservée.

        Ne réserve jamais plus que le disponible.
        Émet ``inventory.stock.reserved``.
        """
        level = await self.get_or_create_level(warehouse_id, product_id)
        to_reserve = min(quantity, level.available)
        if to_reserve <= 0:
            return 0.0

        level.quantity_reserved = float(level.quantity_reserved) + to_reserve
        reservation = StockReservation(
            level_id=level.id,
            order_id=order_id,
            quantity=to_reserve,
            status="active",
            company_id=level.company_id,
        )
        self.session.add(reservation)
        if commit:
            await self.session.commit()

        await event_bus.emit("inventory.stock.reserved", {
            "product_id": product_id,
            "quantity": to_reserve,
            "order_id": order_id,
        })
        return to_reserve

    async def release(
        self,
        product_id: int,
        quantity: float,
        order_id: int | None = None,
        *,
        commit: bool = True,
    ) -> float:
        """Libère une réservation. Émet ``inventory.stock.released``."""
        stmt = select(StockReservation).where(
            StockReservation.status == "active",
            StockReservation.order_id == order_id,
        )
        result = await self.session.execute(stmt)
        remaining = quantity
        released = 0.0
        for res in result.scalars().all():
            take = min(float(res.quantity), remaining)
            if take <= 0:
                break
            res.quantity = float(res.quantity) - take
            if float(res.quantity) <= 0:
                res.status = "released"
            level = await self.session.get(StockLevel, res.level_id)
            if level and level.product_id == product_id:
                level.quantity_reserved = max(
                    float(level.quantity_reserved) - take, 0.0
                )
            released += take
            remaining -= take
        if commit:
            await self.session.commit()

        if released > 0:
            await event_bus.emit("inventory.stock.released", {
                "product_id": product_id,
                "quantity": released,
                "order_id": order_id,
            })
        return released

    async def reserve_across_warehouses(
        self,
        product_id: int,
        quantity: float,
        order_id: int | None = None,
        *,
        commit: bool = True,
    ) -> float:
        """
        Réserve ``quantity`` en parcourant les entrepôts disposant de stock.

        Retourne la quantité effectivement réservée.
        """
        stmt = (
            select(StockLevel)
            .where(StockLevel.product_id == product_id)
            .order_by(StockLevel.id)
        )
        result = await self.session.execute(stmt)
        remaining = quantity
        reserved_total = 0.0
        for level in result.scalars().all():
            if remaining <= 0:
                break
            take = min(level.available, remaining)
            if take <= 0:
                continue
            level.quantity_reserved = float(level.quantity_reserved) + take
            self.session.add(StockReservation(
                level_id=level.id,
                order_id=order_id,
                quantity=take,
                status="active",
                company_id=level.company_id,
            ))
            reserved_total += take
            remaining -= take
        if reserved_total > 0:
            if commit:
                await self.session.commit()
            await event_bus.emit("inventory.stock.reserved", {
                "product_id": product_id,
                "quantity": reserved_total,
                "order_id": order_id,
            })
        return reserved_total

    # ------------------------------------------------------------------ #
    # Sortie de stock à la livraison
    # ------------------------------------------------------------------ #
    async def consume_delivery(self, delivery) -> float:
        """Consomme le stock des lignes d'un bon de livraison (V-01).

        - un bon sans commande ou une commande ``direct`` ne touche pas au
          stock interne ;
        - les produits ``on_demand`` sont ignorés ;
        - les réservations actives de la commande sont consommées en priorité ;
        - le reliquat est prélevé sur le stock réel ; un manque bloque la
          livraison plutôt que de créer un stock négatif silencieux ;
        - chaque prélèvement produit un mouvement ``outbound`` référencé par le
          bon (traçabilité et idempotence par ``stock_consumed_at``).

        Ne commit pas : l'appelant valide la sortie et le statut du bon dans la
        même transaction.
        """
        from app.modules.catalogue.models.product import Product
        from app.modules.sales.models.order import SalesOrder
        from app.shared.enums import StockMovementType

        if getattr(delivery, "stock_consumed_at", None) is not None:
            return 0.0
        if delivery.order_id is None:
            logger.info(
                "BL %s sans commande : aucune sortie de stock interne",
                delivery.reference,
            )
            return 0.0

        order = await self.session.get(SalesOrder, delivery.order_id)
        if order is None:
            return 0.0
        if (order.fulfillment_mode or "stock") == "direct":
            logger.info(
                "BL %s en fulfillment direct : aucune sortie de stock interne",
                delivery.reference,
            )
            return 0.0

        # Agrège les quantités par produit : deux lignes du même article ne
        # doivent pas consommer deux fois la même réservation.
        quantities: dict[int, float] = {}
        for line in getattr(delivery, "lines", []) or []:
            if not line.product_id:
                continue
            product = await self.session.get(Product, line.product_id)
            if product is None:
                continue
            if str(getattr(product, "storage_type", "") or "") == "on_demand":
                continue
            quantity = float(line.quantity or 0)
            if quantity <= 0:
                continue
            quantities[line.product_id] = quantities.get(line.product_id, 0.0) + quantity

        consumed = 0.0
        for product_id, quantity in quantities.items():
            remaining = quantity

            # 1) Réservations actives de la commande pour ce produit.
            reservations = (
                await self.session.execute(
                    select(StockReservation)
                    .join(StockLevel, StockLevel.id == StockReservation.level_id)
                    .where(
                        StockReservation.status == "active",
                        StockReservation.order_id == delivery.order_id,
                        StockLevel.product_id == product_id,
                        StockLevel.company_id == delivery.company_id,
                    )
                    .order_by(StockReservation.id)
                )
            ).scalars().all()
            for reservation in reservations:
                if remaining <= 1e-9:
                    break
                level = await self.session.get(StockLevel, reservation.level_id)
                if level is None:
                    continue
                take = min(
                    float(reservation.quantity),
                    remaining,
                    max(float(level.quantity_on_hand), 0.0),
                )
                if take <= 1e-9:
                    continue
                level.quantity_reserved = max(
                    float(level.quantity_reserved) - take, 0.0
                )
                level.quantity_on_hand = float(level.quantity_on_hand) - take
                reservation.quantity = float(reservation.quantity) - take
                if float(reservation.quantity) <= 1e-9:
                    reservation.status = "consumed"
                self.session.add(
                    StockMovement(
                        movement_type=StockMovementType.OUTBOUND.value,
                        warehouse_id=level.warehouse_id,
                        product_id=product_id,
                        quantity=take,
                        unit_cost=level.unit_cost,
                        reference_document="delivery",
                        reference_id=delivery.id,
                        notes=f"BL {delivery.reference}",
                        company_id=level.company_id,
                        agency_id=delivery.agency_id,
                    )
                )
                remaining -= take
                consumed += take

            consumed = await self._consume_remaining_stock(
                delivery, product_id, remaining, consumed
            )

        await self.session.flush()
        return consumed

    async def return_delivery(
        self,
        delivery,
        reason: str | None = None,
        quantities_by_product: dict[int, float] | None = None,
    ) -> int:
        """Réintègre le stock sorti par un bon de livraison.

        ``quantities_by_product`` permet un retour **partiel** : seules les
        quantités demandées sont reprises, dans les entrepôts d'origine des
        mouvements ``outbound`` du bon. Les retours déjà enregistrés sont
        déduits pour qu'un même mouvement ne soit jamais rejoué deux fois.

        Ne commit pas : l'appelant valide le retour, le statut du bon et
        l'avoir éventuel dans la même transaction.
        """
        from app.shared.enums import StockMovementType

        if delivery.stock_consumed_at is None:
            raise ValueError(
                "Aucune sortie de stock à retourner pour ce bon de livraison."
            )

        movements = (
            await self.session.execute(
                select(StockMovement)
                .where(
                    StockMovement.reference_document == "delivery",
                    StockMovement.reference_id == delivery.id,
                    StockMovement.movement_type == StockMovementType.OUTBOUND.value,
                    StockMovement.company_id == delivery.company_id,
                )
                .order_by(StockMovement.id)
            )
        ).scalars().all()
        if not movements:
            raise ValueError(
                "Aucun mouvement de sortie retrouvé pour ce bon de livraison."
            )

        previous = (
            await self.session.execute(
                select(StockMovement).where(
                    StockMovement.reference_document == "delivery_return",
                    StockMovement.reference_id == delivery.id,
                    StockMovement.movement_type == StockMovementType.RETURN.value,
                    StockMovement.company_id == delivery.company_id,
                )
            )
        ).scalars().all()
        already_returned: dict[int, float] = {}
        for movement in previous:
            already_returned[movement.product_id] = (
                already_returned.get(movement.product_id, 0.0)
                + float(movement.quantity or 0)
            )

        outbound: dict[int, list[StockMovement]] = {}
        for movement in movements:
            outbound.setdefault(movement.product_id, []).append(movement)

        if quantities_by_product is None:
            quantities_by_product = {
                product_id: max(
                    sum(float(m.quantity or 0) for m in product_movements)
                    - already_returned.get(product_id, 0.0),
                    0.0,
                )
                for product_id, product_movements in outbound.items()
            }
            quantities_by_product = {
                product_id: quantity
                for product_id, quantity in quantities_by_product.items()
                if quantity > 1e-9
            }

        returned = 0
        note = f"Retour BL {delivery.reference}"
        if reason:
            note = f"{note} — {reason.strip()[:180]}"

        for product_id, requested in quantities_by_product.items():
            requested = float(requested or 0)
            if requested <= 1e-9:
                continue
            product_movements = outbound.get(product_id, [])
            total_out = sum(float(m.quantity or 0) for m in product_movements)
            already = already_returned.get(product_id, 0.0)
            available = max(total_out - already, 0.0)
            if requested > available + 1e-6:
                raise ValueError(
                    f"Retour impossible pour le produit {product_id} : "
                    f"{requested:.2f} demandé(s), {available:.2f} encore "
                    "retournable(s)."
                )

            # Les retours précédents consomment les mouvements de sortie par
            # le début ; le nouveau retour reprend la suite.
            skip = already
            remaining = requested
            for movement in product_movements:
                if remaining <= 1e-9:
                    break
                quantity = float(movement.quantity or 0)
                if skip >= quantity - 1e-9:
                    skip -= quantity
                    continue
                take = min(quantity - skip, remaining)
                skip = 0.0
                if take <= 1e-9:
                    continue
                level = await self.get_or_create_level(
                    movement.warehouse_id, movement.product_id
                )
                level.quantity_on_hand = float(level.quantity_on_hand) + take
                self.session.add(
                    StockMovement(
                        movement_type=StockMovementType.RETURN.value,
                        warehouse_id=movement.warehouse_id,
                        product_id=movement.product_id,
                        quantity=take,
                        unit_cost=movement.unit_cost,
                        reference_document="delivery_return",
                        reference_id=delivery.id,
                        notes=note,
                        company_id=level.company_id,
                        agency_id=delivery.agency_id,
                    )
                )
                remaining -= take
                returned += 1

            if remaining > 1e-6:
                raise ValueError(
                    f"Stock de retour insuffisant pour le produit {product_id} : "
                    f"{remaining:.2f} unité(s) non retrouvée(s) dans les "
                    "mouvements du bon."
                )

        await self.session.flush()
        return returned

    async def _consume_remaining_stock(
        self, delivery, product_id: int, remaining: float, consumed: float
    ) -> float:
        """Prélève le reliquat non réservé et bloque si le stock manque."""
        from app.shared.enums import StockMovementType

        if remaining <= 1e-9:
            return consumed

        levels = (
            await self.session.execute(
                select(StockLevel)
                .where(
                    StockLevel.product_id == product_id,
                    StockLevel.company_id == delivery.company_id,
                    StockLevel.quantity_on_hand > 0,
                )
                .order_by(StockLevel.id)
            )
        ).scalars().all()
        for level in levels:
            if remaining <= 1e-9:
                break
            take = min(float(level.quantity_on_hand), remaining)
            if take <= 1e-9:
                continue
            level.quantity_on_hand = float(level.quantity_on_hand) - take
            self.session.add(
                StockMovement(
                    movement_type=StockMovementType.OUTBOUND.value,
                    warehouse_id=level.warehouse_id,
                    product_id=product_id,
                    quantity=take,
                    unit_cost=level.unit_cost,
                    reference_document="delivery",
                    reference_id=delivery.id,
                    notes=f"BL {delivery.reference}",
                    company_id=level.company_id,
                    agency_id=delivery.agency_id,
                )
            )
            remaining -= take
            consumed += take

        if remaining > 1e-9:
            raise ValueError(
                "Stock insuffisant pour livrer le bon "
                f"{delivery.reference} : produit {product_id}, "
                f"{remaining:.2f} unité(s) manquante(s). Réceptionnez ou "
                "ajustez le stock avant de valider la livraison."
            )
        return consumed

    # ------------------------------------------------------------------ #
    # Mouvements
    # ------------------------------------------------------------------ #
    async def record_movement(
        self,
        movement_type: str,
        warehouse_id: int,
        product_id: int,
        quantity: float,
        target_warehouse_id: int | None = None,
        unit_cost: float | None = None,
        reference_document: str | None = None,
        reference_id: int | None = None,
        notes: str | None = None,
        *,
        allow_negative: bool = False,
        commit: bool = True,
    ) -> StockMovement:
        """
        Enregistre un mouvement et met à jour les niveaux de stock.

        - ``inbound``    : +quantité
        - ``outbound``   : −quantité
        - ``transfer``   : −source / +cible
        - ``adjustment`` : fixe le niveau réel à ``quantity``
        - ``loss`` / ``damage`` / ``return``
        """
        from app.shared.enums import StockMovementType
        from app.modules.stock.models.inventory import Warehouse

        if movement_type != StockMovementType.ADJUSTMENT.value and quantity <= 0:
            raise ValueError("La quantité du mouvement doit être strictement positive.")

        # Le mouvement hérite du tenant de l'entrepôt
        warehouse = await self.session.get(Warehouse, warehouse_id)
        if warehouse is None:
            raise ValueError(f"Entrepôt {warehouse_id} introuvable")
        company_id = warehouse.company_id

        movement = StockMovement(
            movement_type=movement_type,
            warehouse_id=warehouse_id,
            target_warehouse_id=target_warehouse_id,
            product_id=product_id,
            quantity=quantity,
            unit_cost=unit_cost,
            reference_document=reference_document,
            reference_id=reference_id,
            notes=notes,
            company_id=company_id,
        )
        self.session.add(movement)

        if movement_type == StockMovementType.INBOUND.value:
            level = await self._get_level(warehouse_id, product_id, company_id)
            level.quantity_on_hand = float(level.quantity_on_hand) + quantity
            if unit_cost:
                level.unit_cost = unit_cost
        elif movement_type == StockMovementType.OUTBOUND.value:
            level = await self._get_level(warehouse_id, product_id, company_id)
            new_qty = float(level.quantity_on_hand) - quantity
            if new_qty < -1e-9 and not allow_negative:
                raise ValueError(
                    f"Stock insuffisant pour le produit {product_id} : "
                    f"disponible {float(level.quantity_on_hand):.2f}, "
                    f"sortie demandée {quantity:.2f}."
                )
            level.quantity_on_hand = new_qty
        elif (
            movement_type == StockMovementType.TRANSFER.value
            and target_warehouse_id
        ):
            src = await self._get_level(warehouse_id, product_id, company_id)
            new_qty = float(src.quantity_on_hand) - quantity
            if new_qty < -1e-9 and not allow_negative:
                raise ValueError(
                    f"Stock insuffisant pour le transfert du produit {product_id} : "
                    f"disponible {float(src.quantity_on_hand):.2f}, "
                    f"quantité demandée {quantity:.2f}."
                )
            src.quantity_on_hand = new_qty
            dst = await self._get_level(target_warehouse_id, product_id, company_id)
            dst.quantity_on_hand = float(dst.quantity_on_hand) + quantity
        elif movement_type == StockMovementType.ADJUSTMENT.value:
            level = await self._get_level(warehouse_id, product_id, company_id)
            level.quantity_on_hand = quantity
        elif movement_type in (
            StockMovementType.LOSS.value,
            StockMovementType.DAMAGE.value,
        ):
            level = await self._get_level(warehouse_id, product_id, company_id)
            new_qty = float(level.quantity_on_hand) - abs(quantity)
            if new_qty < -1e-9 and not allow_negative:
                raise ValueError(
                    f"Stock insuffisant pour la perte/avarie du produit {product_id} : "
                    f"disponible {float(level.quantity_on_hand):.2f}, "
                    f"quantité {abs(quantity):.2f}."
                )
            level.quantity_on_hand = new_qty
        elif movement_type == StockMovementType.RETURN.value:
            level = await self._get_level(warehouse_id, product_id, company_id)
            level.quantity_on_hand = float(level.quantity_on_hand) + abs(quantity)

        if commit:
            await self.session.commit()
        await self.session.refresh(movement)
        return movement

    async def _get_level(
        self, warehouse_id: int, product_id: int, company_id: int
    ) -> StockLevel:
        """Récupère ou crée le niveau de stock avec le bon tenant."""
        level = await self.get_or_create_level(warehouse_id, product_id)
        if level.company_id is None:
            level.company_id = company_id
        return level