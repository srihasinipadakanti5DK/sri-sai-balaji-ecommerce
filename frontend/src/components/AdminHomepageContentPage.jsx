import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useLanguage } from "../i18n/LanguageContext";

export default function AdminHomepageContentPage() {
  const { t, lv } = useLanguage();
  const [tab, setTab] = useState("sections");
  const [sections, setSections] = useState([]);
  const [banners, setBanners] = useState([]);
  const [pages, setPages] = useState([]);
  const [faqs, setFaqs] = useState([]);
  const [catalogCategories, setCatalogCategories] = useState([]);
  const [catalogProducts, setCatalogProducts] = useState([]);

  const [bannerForm, setBannerForm] = useState({
    id: null, title: "", description: "", image_url: "", button_text: "", button_url: "",
    is_active: true, start_date: "", end_date: "", display_order: 0,
  });
  const [editingPage, setEditingPage] = useState(null);
  const [faqForm, setFaqForm] = useState({
    id: null, question: "", question_te: "", answer: "", answer_te: "", is_active: true, display_order: 0,
  });
  const [confirmDelete, setConfirmDelete] = useState(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [secRes, banRes, pagRes, faqRes, catRes, prodRes] = await Promise.all([
        apiRequest("/api/admin/content/homepage"),
        apiRequest("/api/admin/content/banners"),
        apiRequest("/api/admin/content/pages"),
        apiRequest("/api/admin/content/faqs"),
        apiRequest("/api/categories"),
        apiRequest("/api/products"),
      ]);
      setSections(secRes.sections || []);
      setBanners(banRes.banners || []);
      setPages(pagRes.pages || []);
      setFaqs(faqRes.faqs || []);
      setCatalogCategories(catRes.categories || []);
      setCatalogProducts(prodRes.products || []);
    } catch (err) {
      setError(err.message || "Could not load content management data.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  function updateSection(idx, field, val) {
    setSections((prev) => prev.map((s, i) => (i === idx ? { ...s, [field]: val } : s)));
  }

  async function handleSaveSections(e) {
    e.preventDefault();
    setError("");
    setSuccess("");
    try {
      const payload = sections.map((s) => ({
        section_key: s.section_key,
        heading: s.heading || "",
        heading_te: s.heading_te || "",
        subheading: s.subheading || "",
        subheading_te: s.subheading_te || "",
        description: s.description || "",
        description_te: s.description_te || "",
        image_url: s.image_url || "",
        mobile_image_url: s.mobile_image_url || "",
        primary_btn_text: s.primary_btn_text || "",
        primary_btn_text_te: s.primary_btn_text_te || "",
        primary_btn_url: s.primary_btn_url || "",
        secondary_btn_text: s.secondary_btn_text || "",
        secondary_btn_text_te: s.secondary_btn_text_te || "",
        secondary_btn_url: s.secondary_btn_url || "",
        selected_ids: s.selected_ids || [],
        is_enabled: Boolean(s.is_enabled),
        display_order: Number(s.display_order || 0),
      }));
      const res = await apiRequest("/api/admin/content/homepage", {
        method: "PUT",
        body: { sections: payload },
      });
      setSections(res.sections || []);
      setSuccess("Homepage sections saved.");
    } catch (err) {
      setError(err.message || "Could not save homepage sections.");
    }
  }

  async function handleSaveBanner(e) {
    e.preventDefault();
    setError("");
    setSuccess("");
    try {
      const body = {
        title: bannerForm.title.trim(),
        description: bannerForm.description.trim(),
        image_url: bannerForm.image_url.trim(),
        button_text: bannerForm.button_text.trim(),
        button_url: bannerForm.button_url.trim(),
        is_active: Boolean(bannerForm.is_active),
        start_date: bannerForm.start_date || null,
        end_date: bannerForm.end_date || null,
        display_order: Number(bannerForm.display_order || 0),
      };
      if (bannerForm.id) {
        await apiRequest(`/api/admin/content/banners/${bannerForm.id}`, { method: "PUT", body });
        setSuccess("Banner updated.");
      } else {
        await apiRequest("/api/admin/content/banners", { method: "POST", body });
        setSuccess("Banner created.");
      }
      setBannerForm({ id: null, title: "", description: "", image_url: "", button_text: "", button_url: "", is_active: true, start_date: "", end_date: "", display_order: 0 });
      await loadAll();
    } catch (err) {
      setError(err.message || "Could not save banner.");
    }
  }

  async function handleDeleteBanner(id) {
    setError("");
    setSuccess("");
    try {
      await apiRequest(`/api/admin/content/banners/${id}`, { method: "DELETE" });
      setConfirmDelete(null);
      setSuccess("Banner deleted.");
      await loadAll();
    } catch (err) {
      setError(err.message || "Could not delete banner.");
    }
  }

  async function handleSavePage(e) {
    e.preventDefault();
    if (!editingPage) return;
    setError("");
    setSuccess("");
    try {
      await apiRequest(`/api/admin/content/pages/${editingPage.slug}`, {
        method: "PUT",
        body: {
          title: editingPage.title.trim(),
          title_te: (editingPage.title_te || "").trim() || null,
          content: editingPage.content,
          content_te: (editingPage.content_te || "").trim() || null,
          is_published: Boolean(editingPage.is_published),
        },
      });
      setSuccess(`Page '/${editingPage.slug}' saved.`);
      setEditingPage(null);
      await loadAll();
    } catch (err) {
      setError(err.message || "Could not save page.");
    }
  }

  async function handleSaveFaq(e) {
    e.preventDefault();
    setError("");
    setSuccess("");
    try {
      const body = {
        question: faqForm.question.trim(),
        question_te: (faqForm.question_te || "").trim() || null,
        answer: faqForm.answer.trim(),
        answer_te: (faqForm.answer_te || "").trim() || null,
        is_active: Boolean(faqForm.is_active),
        display_order: Number(faqForm.display_order || 0),
      };
      if (faqForm.id) {
        await apiRequest(`/api/admin/content/faqs/${faqForm.id}`, { method: "PUT", body });
        setSuccess("FAQ updated.");
      } else {
        await apiRequest("/api/admin/content/faqs", { method: "POST", body });
        setSuccess("FAQ created.");
      }
      setFaqForm({ id: null, question: "", question_te: "", answer: "", answer_te: "", is_active: true, display_order: 0 });
      await loadAll();
    } catch (err) {
      setError(err.message || "Could not save FAQ.");
    }
  }

  async function handleDeleteFaq(id) {
    setError("");
    setSuccess("");
    try {
      await apiRequest(`/api/admin/content/faqs/${id}`, { method: "DELETE" });
      setConfirmDelete(null);
      setSuccess("FAQ deleted.");
      await loadAll();
    } catch (err) {
      setError(err.message || "Could not delete FAQ.");
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      {error && <div className="alert-banner alert-error" role="alert">{error}</div>}
      {success && <div className="alert-banner alert-success" role="status">{success}</div>}

      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
        {[
          ["sections", "Homepage Sections & Hero"],
          ["banners", `Banners (${banners.length})`],
          ["pages", `Public Pages (${pages.length})`],
          ["faqs", `FAQs (${faqs.length})`],
        ].map(([k, label]) => (
          <button key={k} type="button" className={`btn btn-sm ${tab === k ? "btn-primary" : "btn-secondary"}`} onClick={() => setTab(k)}>
            {label}
          </button>
        ))}
      </div>

      {loading ? <p className="muted-text">Loading content...</p> : tab === "sections" ? (
        <form onSubmit={handleSaveSections} className="panel" style={{ display: "grid", gap: "1rem" }}>
          <h2 style={{ margin: 0 }}>Homepage Hero &amp; Sections</h2>
          {sections.map((s, idx) => (
            <div key={s.section_key} style={{ border: "1px solid #e2e8f0", borderRadius: 8, padding: "0.9rem", display: "grid", gap: "0.6rem" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
                <strong>Section: <code>{s.section_key}</code></strong>
                <div style={{ display: "flex", gap: "0.75rem", alignItems: "center" }}>
                  <label style={{ display: "flex", gap: "0.35rem", alignItems: "center" }}>
                    <input type="checkbox" checked={Boolean(s.is_enabled)} onChange={(e) => updateSection(idx, "is_enabled", e.target.checked ? 1 : 0)} />
                    <span>Enabled</span>
                  </label>
                  <label>
                    Order <input type="number" min="0" value={s.display_order} onChange={(e) => updateSection(idx, "display_order", Number(e.target.value || 0))} style={{ width: 65 }} />
                  </label>
                </div>
              </div>
              <input type="text" placeholder="Heading" value={s.heading} onChange={(e) => updateSection(idx, "heading", e.target.value)} />
              <input type="text" placeholder={t("admin:teluguHeadingLabel")} value={s.heading_te || ""} onChange={(e) => updateSection(idx, "heading_te", e.target.value)} />
              {s.section_key === "hero" && (
                <>
                  <input type="text" placeholder="Subheading" value={s.subheading} onChange={(e) => updateSection(idx, "subheading", e.target.value)} />
                  <input type="text" placeholder={t("admin:teluguSubheadingLabel")} value={s.subheading_te || ""} onChange={(e) => updateSection(idx, "subheading_te", e.target.value)} />
                </>
              )}
              <textarea rows={2} placeholder="Description" value={s.description} onChange={(e) => updateSection(idx, "description", e.target.value)} />
              <textarea rows={2} placeholder={t("admin:teluguDescLabel")} value={s.description_te || ""} onChange={(e) => updateSection(idx, "description_te", e.target.value)} />
              {s.section_key === "hero" && (
                <input type="text" placeholder="Hero Image URL (optional)" value={s.image_url} onChange={(e) => updateSection(idx, "image_url", e.target.value)} />
              )}
              <div style={{ display: "grid", gap: "0.5rem", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))" }}>
                <input type="text" placeholder="Primary Button Text" value={s.primary_btn_text} onChange={(e) => updateSection(idx, "primary_btn_text", e.target.value)} />
                <input type="text" placeholder={t("admin:teluguPrimaryBtnLabel")} value={s.primary_btn_text_te || ""} onChange={(e) => updateSection(idx, "primary_btn_text_te", e.target.value)} />
                <input type="text" placeholder="Primary Button URL" value={s.primary_btn_url} onChange={(e) => updateSection(idx, "primary_btn_url", e.target.value)} />
                <input type="text" placeholder="Secondary Button Text" value={s.secondary_btn_text} onChange={(e) => updateSection(idx, "secondary_btn_text", e.target.value)} />
                <input type="text" placeholder={t("admin:teluguSecondaryBtnLabel")} value={s.secondary_btn_text_te || ""} onChange={(e) => updateSection(idx, "secondary_btn_text_te", e.target.value)} />
                <input type="text" placeholder="Secondary Button URL" value={s.secondary_btn_url} onChange={(e) => updateSection(idx, "secondary_btn_url", e.target.value)} />
              </div>
              {s.section_key === "featured_categories" && catalogCategories.length > 0 && (
                <label>
                  Featured Categories (optional; leave unselected to show all active)
                  <select
                    multiple
                    value={(s.selected_ids || []).map(String)}
                    onChange={(e) =>
                      updateSection(
                        idx,
                        "selected_ids",
                        Array.from(e.target.selectedOptions).map((opt) => Number(opt.value))
                      )
                    }
                    style={{ width: "100%", minHeight: 80 }}
                  >
                    {catalogCategories.map((c) => (
                      <option key={c.id} value={c.id}>{c.name}</option>
                    ))}
                  </select>
                </label>
              )}
              {s.section_key === "featured_products" && catalogProducts.length > 0 && (
                <label>
                  Featured Products (optional; leave unselected to show in-stock items)
                  <select
                    multiple
                    value={(s.selected_ids || []).map(String)}
                    onChange={(e) =>
                      updateSection(
                        idx,
                        "selected_ids",
                        Array.from(e.target.selectedOptions).map((opt) => Number(opt.value))
                      )
                    }
                    style={{ width: "100%", minHeight: 90 }}
                  >
                    {catalogProducts.map((p) => (
                      <option key={p.id} value={p.id}>{p.name}</option>
                    ))}
                  </select>
                </label>
              )}
            </div>
          ))}
          <div>
            <button type="submit" className="btn btn-primary">Save Homepage Sections</button>
          </div>
        </form>
      ) : tab === "banners" ? (
        <section className="panel" style={{ display: "grid", gap: "1rem" }}>
          <h2 style={{ margin: 0 }}>{bannerForm.id ? "Edit Banner" : "Create Promotional Banner"}</h2>
          <form onSubmit={handleSaveBanner} style={{ display: "grid", gap: "0.65rem", maxWidth: 640 }}>
            <input type="text" placeholder="Banner Title" value={bannerForm.title} onChange={(e) => setBannerForm({ ...bannerForm, title: e.target.value })} required />
            <textarea rows={2} placeholder="Description" value={bannerForm.description} onChange={(e) => setBannerForm({ ...bannerForm, description: e.target.value })} />
            <input type="text" placeholder="Image URL (optional)" value={bannerForm.image_url} onChange={(e) => setBannerForm({ ...bannerForm, image_url: e.target.value })} />
            <div style={{ display: "grid", gap: "0.5rem", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))" }}>
              <input type="text" placeholder="Button Label" value={bannerForm.button_text} onChange={(e) => setBannerForm({ ...bannerForm, button_text: e.target.value })} />
              <input type="text" placeholder="Button URL (e.g. / or #catalog)" value={bannerForm.button_url} onChange={(e) => setBannerForm({ ...bannerForm, button_url: e.target.value })} />
              <input type="date" value={bannerForm.start_date} onChange={(e) => setBannerForm({ ...bannerForm, start_date: e.target.value })} />
              <input type="date" value={bannerForm.end_date} onChange={(e) => setBannerForm({ ...bannerForm, end_date: e.target.value })} />
            </div>
            <div style={{ display: "flex", gap: "0.75rem", alignItems: "center" }}>
              <label style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
                <input type="checkbox" checked={bannerForm.is_active} onChange={(e) => setBannerForm({ ...bannerForm, is_active: e.target.checked })} />
                <span>Active</span>
              </label>
              <label>Order <input type="number" min="0" value={bannerForm.display_order} onChange={(e) => setBannerForm({ ...bannerForm, display_order: Number(e.target.value || 0) })} style={{ width: 65 }} /></label>
            </div>
            {bannerForm.title && (
              <div style={{ background: "#f0fdf4", border: "1px solid #86efac", borderRadius: 8, padding: "0.75rem" }}>
                <strong>Preview:</strong> {bannerForm.title}
                {bannerForm.description && <div className="muted-text">{bannerForm.description}</div>}
              </div>
            )}
            <div style={{ display: "flex", gap: "0.5rem" }}>
              <button type="submit" className="btn btn-primary btn-sm">{bannerForm.id ? "Update Banner" : "Add Banner"}</button>
              {bannerForm.id && (
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setBannerForm({ id: null, title: "", description: "", image_url: "", button_text: "", button_url: "", is_active: true, start_date: "", end_date: "", display_order: 0 })}>
                  Cancel Edit
                </button>
              )}
            </div>
          </form>
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>Title</th><th>Dates</th><th>Status</th><th>Order</th><th>Actions</th></tr></thead>
              <tbody>
                {banners.length === 0 ? <tr><td colSpan={5} className="muted-text">No banners yet.</td></tr> : banners.map((b) => (
                  <tr key={b.id}>
                    <td><strong>{b.title}</strong></td>
                    <td>{b.start_date || "-"} to {b.end_date || "-"}</td>
                    <td>{b.is_active ? "Active" : "Inactive"}</td>
                    <td>{b.display_order}</td>
                    <td style={{ display: "flex", gap: "0.4rem" }}>
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => setBannerForm({ ...b, start_date: b.start_date || "", end_date: b.end_date || "", is_active: Boolean(b.is_active) })}>Edit</button>
                      {confirmDelete === `banner:${b.id}` ? (
                        <button type="button" className="btn btn-primary btn-sm" onClick={() => handleDeleteBanner(b.id)}>Confirm Delete</button>
                      ) : (
                        <button type="button" className="btn btn-secondary btn-sm" onClick={() => setConfirmDelete(`banner:${b.id}`)}>Delete</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : tab === "pages" ? (
        <section className="panel" style={{ display: "grid", gap: "1rem" }}>
          <h2 style={{ margin: 0 }}>Public Website Pages</h2>
          {editingPage && (
            <form onSubmit={handleSavePage} style={{ display: "grid", gap: "0.65rem", padding: "0.9rem", border: "1px solid #cbd5e1", borderRadius: 8 }}>
              <strong>Editing /{editingPage.slug}</strong>
              <input type="text" value={editingPage.title} onChange={(e) => setEditingPage({ ...editingPage, title: e.target.value })} required />
              <input type="text" placeholder={t("admin:teluguTitleLabel")} value={editingPage.title_te || ""} onChange={(e) => setEditingPage({ ...editingPage, title_te: e.target.value })} />
              <textarea rows={6} value={editingPage.content} onChange={(e) => setEditingPage({ ...editingPage, content: e.target.value })} />
              <textarea rows={6} placeholder={t("admin:teluguContentLabel")} value={editingPage.content_te || ""} onChange={(e) => setEditingPage({ ...editingPage, content_te: e.target.value })} />
              <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
                <input type="checkbox" checked={Boolean(editingPage.is_published)} onChange={(e) => setEditingPage({ ...editingPage, is_published: e.target.checked ? 1 : 0 })} />
                <span>Published (visible publicly)</span>
              </label>
              <div style={{ background: "#f8fafc", border: "1px solid #e2e8f0", borderRadius: 6, padding: "0.75rem" }}>
                <strong>Preview: {editingPage.title}</strong>
                <div className="muted-text" style={{ whiteSpace: "pre-line", marginTop: "0.35rem" }}>{editingPage.content}</div>
              </div>
              <div style={{ display: "flex", gap: "0.5rem" }}>
                <button type="submit" className="btn btn-primary btn-sm">Save Page</button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setEditingPage(null)}>Cancel</button>
              </div>
            </form>
          )}
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>Slug</th><th>Title</th><th>Status</th><th>Action</th></tr></thead>
              <tbody>
                {pages.map((p) => (
                  <tr key={p.id}>
                    <td><code>/{p.slug}</code></td>
                    <td>{p.title}</td>
                    <td>{p.is_published ? "Published" : "Draft"}</td>
                    <td><button type="button" className="btn btn-secondary btn-sm" onClick={() => setEditingPage({ ...p })}>Edit</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : (
        <section className="panel" style={{ display: "grid", gap: "1rem" }}>
          <h2 style={{ margin: 0 }}>{faqForm.id ? "Edit FAQ" : "Add FAQ"}</h2>
          <form onSubmit={handleSaveFaq} style={{ display: "grid", gap: "0.65rem", maxWidth: 640 }}>
            <input type="text" placeholder="Question" value={faqForm.question} onChange={(e) => setFaqForm({ ...faqForm, question: e.target.value })} required />
            <input type="text" placeholder={t("admin:teluguQuestionLabel")} value={faqForm.question_te || ""} onChange={(e) => setFaqForm({ ...faqForm, question_te: e.target.value })} />
            <textarea rows={3} placeholder="Answer" value={faqForm.answer} onChange={(e) => setFaqForm({ ...faqForm, answer: e.target.value })} required />
            <textarea rows={3} placeholder={t("admin:teluguAnswerLabel")} value={faqForm.answer_te || ""} onChange={(e) => setFaqForm({ ...faqForm, answer_te: e.target.value })} />
            <div style={{ display: "flex", gap: "0.75rem", alignItems: "center" }}>
              <label style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
                <input type="checkbox" checked={faqForm.is_active} onChange={(e) => setFaqForm({ ...faqForm, is_active: e.target.checked })} />
                <span>Active</span>
              </label>
              <label>Order <input type="number" min="0" value={faqForm.display_order} onChange={(e) => setFaqForm({ ...faqForm, display_order: Number(e.target.value || 0) })} style={{ width: 65 }} /></label>
            </div>
            <div style={{ display: "flex", gap: "0.5rem" }}>
              <button type="submit" className="btn btn-primary btn-sm">{faqForm.id ? "Update FAQ" : "Add FAQ"}</button>
              {faqForm.id && (
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setFaqForm({ id: null, question: "", question_te: "", answer: "", answer_te: "", is_active: true, display_order: 0 })}>Cancel Edit</button>
              )}
            </div>
          </form>
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>Question</th><th>Status</th><th>Order</th><th>Actions</th></tr></thead>
              <tbody>
                {faqs.map((f) => (
                  <tr key={f.id}>
                    <td>{lv(f, "question")}</td>
                    <td>{f.is_active ? "Active" : "Inactive"}</td>
                    <td>{f.display_order}</td>
                    <td style={{ display: "flex", gap: "0.4rem" }}>
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => setFaqForm({ ...f, is_active: Boolean(f.is_active) })}>Edit</button>
                      {confirmDelete === `faq:${f.id}` ? (
                        <button type="button" className="btn btn-primary btn-sm" onClick={() => handleDeleteFaq(f.id)}>Confirm Delete</button>
                      ) : (
                        <button type="button" className="btn btn-secondary btn-sm" onClick={() => setConfirmDelete(`faq:${f.id}`)}>Delete</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
