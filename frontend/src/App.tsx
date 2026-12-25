import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AppProvider } from "@/context/AppContext";
import { Layout } from "@/components/Layout";
import { HomePage } from "@/pages/HomePage";
import { UploadPage } from "@/pages/UploadPage";
import { OverviewPage } from "@/pages/OverviewPage";
import { RisksPage } from "@/pages/RisksPage";
import { ContradictionsPage } from "@/pages/ContradictionsPage";
import { ComparePage } from "@/pages/ComparePage";
import { ObligationsPage } from "@/pages/ObligationsPage";
import { AskPage } from "@/pages/AskPage";
import { EvaluationPage } from "@/pages/EvaluationPage";

export default function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <Layout>
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/upload" element={<UploadPage />} />
            <Route path="/overview" element={<OverviewPage />} />
            <Route path="/risks" element={<RisksPage />} />
            <Route path="/contradictions" element={<ContradictionsPage />} />
            <Route path="/compare" element={<ComparePage />} />
            <Route path="/obligations" element={<ObligationsPage />} />
            <Route path="/ask" element={<AskPage />} />
            <Route path="/evaluation" element={<EvaluationPage />} />
          </Routes>
        </Layout>
      </BrowserRouter>
    </AppProvider>
  );
}
