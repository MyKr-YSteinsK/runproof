declare module "*integrations/openjiuwen/decision_language.js" {
  type Question = import("./decisionFiles").Question;
  export function decisionLanguage(label: (cn: string, en: string) => string): {
    title: (item: Question) => string;
    observation: (item: Question) => string;
    option: (item: Question, action: import("./decisionFiles").Action) => string;
  };
}
