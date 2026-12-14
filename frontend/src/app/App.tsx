import { Navigate, Route, Routes } from "react-router-dom";
import { Shell } from "./Shell";
import { CatalogsPage } from "../features/catalogs/CatalogsPage";
import { FolderPage } from "../features/catalogs/FolderPage";
import { CatalogDetailPage } from "../features/catalogs/CatalogDetailPage";
import { ProductDetailPage } from "../features/products/ProductDetailPage";
import { SearchPage } from "../features/search/SearchPage";
import { OrderPage } from "../features/orders/OrderPage";
import { QuotationsPage } from "../features/quotations/QuotationsPage";
import { QuotationDetailPage } from "../features/quotations/QuotationDetailPage";
import { EmptyState, LinkButton } from "../components/ui";

export function App() {
  return (
    <Routes>
      <Route element={<Shell />}>
        <Route index element={<Navigate to="/catalogs" replace />} />
        <Route path="/catalogs" element={<CatalogsPage />} />
        <Route path="/catalogs/folder/:folderKey" element={<FolderPage />} />
        <Route path="/catalogs/:catalogId" element={<CatalogDetailPage />} />
        <Route path="/products/:productId" element={<ProductDetailPage />} />
        <Route path="/search" element={<SearchPage />} />
        <Route path="/order" element={<OrderPage />} />
        <Route path="/quotations" element={<QuotationsPage />} />
        <Route path="/quotations/:quotationId" element={<QuotationDetailPage />} />
        <Route path="*" element={<EmptyState title="Page not found" action={<LinkButton to="/catalogs">Go to Catalogs</LinkButton>}>That address does not exist.</EmptyState>} />
      </Route>
    </Routes>
  );
}
