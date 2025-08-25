from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.naive_bayes import MultinomialNB
import pickle

class NewsClassifier:
    def __init__(self):
        self.vectorizer = TfidfVectorizer()
        self.model = MultinomialNB()

    def train(self, texts, labels):
        X = self.vectorizer.fit_transform(texts)
        self.model.fit(X, labels)
        self.save_model()

    def predict(self, text):
        X = self.vectorizer.transform([text])
        return self.model.predict(X)[0]

    def save_model(self):
        with open("news_model.pkl", "wb") as f:
            pickle.dump((self.vectorizer, self.model), f)

    def load_model(self):
        with open("news_model.pkl", "rb") as f:
            self.vectorizer, self.model = pickle.load(f)
