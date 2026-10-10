import { createRouter, createWebHistory } from "vue-router";
import DatasetDetailView from "./views/DatasetDetailView.vue";
import DatasetImportView from "./views/DatasetImportView.vue";
import DatasetListView from "./views/DatasetListView.vue";
import EvaluationCreateView from "./views/EvaluationCreateView.vue";
import EvaluationDetailView from "./views/EvaluationDetailView.vue";
import EvaluationListView from "./views/EvaluationListView.vue";
import LeaderboardDetailView from "./views/LeaderboardDetailView.vue";
import LeaderboardFormView from "./views/LeaderboardFormView.vue";
import LeaderboardListView from "./views/LeaderboardListView.vue";
import ManagementView from "./views/ManagementView.vue";

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", redirect: "/datasets" },
    { path: "/datasets", name: "datasets", component: DatasetListView },
    { path: "/datasets/import", name: "dataset-import", component: DatasetImportView },
    { path: "/datasets/manage", name: "dataset-manage", component: ManagementView },
    { path: "/datasets/:datasetId", name: "dataset-detail", component: DatasetDetailView, props: true },
    { path: "/leaderboards", name: "leaderboards", component: LeaderboardListView },
    { path: "/leaderboards/create", name: "leaderboard-create", component: LeaderboardFormView },
    { path: "/leaderboards/:leaderboardId", name: "leaderboard-detail", component: LeaderboardDetailView, props: true },
    { path: "/leaderboards/:leaderboardId/edit", name: "leaderboard-edit", component: LeaderboardFormView, props: true },
    { path: "/evaluations", name: "evaluations", component: EvaluationListView },
    { path: "/evaluations/create", name: "evaluation-create", component: EvaluationCreateView },
    { path: "/evaluations/:taskId", name: "evaluation-detail", component: EvaluationDetailView, props: true },
  ],
});
