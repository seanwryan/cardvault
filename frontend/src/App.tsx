import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AppLayout } from './layouts/AppLayout'
import { AddCardPage } from './pages/AddCardPage'
import { CardDetailPage } from './pages/CardDetailPage'
import { CardsPage } from './pages/CardsPage'
import { CatalogImportPage } from './pages/CatalogImportPage'
import { CatalogPage } from './pages/CatalogPage'
import { CatalogSetDetailPage } from './pages/CatalogSetDetailPage'
import { CardSightUsagePage } from './pages/CardSightUsagePage'
import { CollectionDetailPage } from './pages/CollectionDetailPage'
import { CollectionsPage } from './pages/CollectionsPage'
import { DashboardPage } from './pages/DashboardPage'
import { IntegrationRunDetailPage } from './pages/IntegrationRunDetailPage'
import { IntegrationsPage } from './pages/IntegrationsPage'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppLayout />}>
          <Route index element={<DashboardPage />} />
          <Route path="cards" element={<CardsPage />} />
          <Route path="cards/new" element={<AddCardPage />} />
          <Route path="cards/:cardId" element={<CardDetailPage />} />
          <Route path="collections" element={<CollectionsPage />} />
          <Route path="collections/:collectionId" element={<CollectionDetailPage />} />
          <Route path="catalog" element={<CatalogPage />} />
          <Route path="catalog/import" element={<CatalogImportPage />} />
          <Route
            path="import"
            element={<Navigate to="/collections" replace />}
          />
          <Route
            path="import/parallels"
            element={<Navigate to="/collections" replace />}
          />
          <Route
            path="parallels/import"
            element={<Navigate to="/collections" replace />}
          />
          <Route path="catalog/sets/:setId" element={<CatalogSetDetailPage />} />
          <Route path="usage" element={<CardSightUsagePage />} />
          <Route path="integrations" element={<IntegrationsPage />} />
          <Route path="integrations/runs/:runId" element={<IntegrationRunDetailPage />} />
          <Route path="integrations/cardsight" element={<Navigate to="/usage" replace />} />
          <Route path="collection" element={<Navigate to="/cards" replace />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
